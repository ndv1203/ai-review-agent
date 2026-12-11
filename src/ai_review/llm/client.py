"""Provider-agnostic LLMClient protocol, managed wrapper, and factory."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ValidationError

from ai_review.config import LoadedConfig, ModelSpec
from ai_review.llm.types import (
    LLMBudgetExceededError,
    LLMPermanentError,
    LLMRateLimitError,
    LLMResponse,
    LLMSchemaError,
    LLMTransientError,
    Message,
    TokenUsage,
    ToolSpec,
)
from ai_review.logging_utils import get_run_logger
from ai_review.metrics.tracker import LLMCallMetric, MetricsRecorder, estimate_cost_usd

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


@runtime_checkable
class LLMClient(Protocol):
    """Common interface for all LLM calls across the system (spec/04-llm-provider.md)."""

    def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...


@runtime_checkable
class ProviderAdapter(Protocol):
    """Low-level provider adapter that translates request/response formats only."""

    provider: str

    def generate(
        self,
        *,
        model: str,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse: ...


def _extract_json_payload(text: str) -> str:
    stripped = text.strip()
    match = _JSON_FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    return stripped


def _parse_structured_output(text: str, schema: type[BaseModel]) -> BaseModel:
    cleaned = _extract_json_payload(text)
    return schema.model_validate_json(cleaned)


class ManagedLLMClient:
    """LLMClient implementation adding retry, schema validation, budget guard, and metrics."""

    def __init__(
        self,
        *,
        loaded_config: LoadedConfig,
        role: str,
        adapter: ProviderAdapter,
        metrics: MetricsRecorder,
        run_id: str,
        pr_id: str = "local",
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if role not in loaded_config.app.roles:
            raise LLMPermanentError(f"Unknown agent role in config: '{role}'")
        self._loaded_config = loaded_config
        self._role = role
        self._role_cfg = loaded_config.app.roles[role]
        self._adapter = adapter
        self._metrics = metrics
        self._run_id = run_id
        self._pr_id = pr_id
        self._sleep = sleep_fn
        self._logger = get_run_logger("ai_review.llm.client", run_id=run_id, pr_id=pr_id)

        model_spec = loaded_config.registry.get_model(
            self._role_cfg.provider,
            self._role_cfg.model,
        )
        if model_spec is None:
            raise LLMPermanentError(
                f"Model {self._role_cfg.provider}/{self._role_cfg.model} not found in models.yaml"
            )
        self._model_spec: ModelSpec = model_spec

    def _check_budget(self) -> None:
        used = self._metrics.total_tokens_for_pr(self._pr_id)
        limit = self._loaded_config.app.limits.max_tokens_per_pr
        if used >= limit:
            raise LLMBudgetExceededError(
                f"Token budget exceeded for pr_id='{self._pr_id}': used {used} >= limit {limit}"
            )

    def _call_with_transient_retries(
        self,
        *,
        messages: list[Message],
        tools: list[ToolSpec] | None,
        native_schema: type[BaseModel] | None,
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        retry_cfg = self._loaded_config.app.retry
        max_attempts = retry_cfg.max_transient_retries + 1

        for attempt in range(max_attempts):
            self._check_budget()
            started = time.perf_counter()
            try:
                response = self._adapter.generate(
                    model=self._role_cfg.model,
                    messages=messages,
                    tools=tools,
                    response_schema=native_schema,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            except LLMTransientError as exc:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self._metrics.record(
                    LLMCallMetric(
                        run_id=self._run_id,
                        pr_id=self._pr_id,
                        role=self._role,
                        provider=self._role_cfg.provider,
                        model=self._role_cfg.model,
                        tokens_in=0,
                        tokens_out=0,
                        cost_estimate=0.0,
                        latency_ms=latency_ms,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                )
                if attempt + 1 >= max_attempts:
                    raise
                delay = min(
                    retry_cfg.backoff_base_seconds * (2**attempt),
                    retry_cfg.backoff_max_seconds,
                )
                if isinstance(exc, LLMRateLimitError) and exc.retry_after_seconds is not None:
                    delay = min(max(delay, exc.retry_after_seconds), retry_cfg.backoff_max_seconds)
                self._logger.warning(
                    "Transient LLM error; backing off %.2fs before retry %d/%d: %s",
                    delay,
                    attempt + 1,
                    retry_cfg.max_transient_retries,
                    exc,
                )
                if delay > 0:
                    self._sleep(delay)
                continue
            except Exception as exc:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                self._metrics.record(
                    LLMCallMetric(
                        run_id=self._run_id,
                        pr_id=self._pr_id,
                        role=self._role,
                        provider=self._role_cfg.provider,
                        model=self._role_cfg.model,
                        tokens_in=0,
                        tokens_out=0,
                        cost_estimate=0.0,
                        latency_ms=latency_ms,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                )
                raise

            cost = estimate_cost_usd(
                self._model_spec,
                response.usage.tokens_in,
                response.usage.tokens_out,
            )
            measured_latency = (
                response.latency_ms
                if response.latency_ms > 0
                else round((time.perf_counter() - started) * 1000.0, 2)
            )
            normalized = response.model_copy(
                update={
                    "latency_ms": measured_latency,
                    "usage": TokenUsage(
                        tokens_in=response.usage.tokens_in,
                        tokens_out=response.usage.tokens_out,
                        cost_estimate=cost,
                    ),
                }
            )
            self._metrics.record(
                LLMCallMetric(
                    run_id=self._run_id,
                    pr_id=self._pr_id,
                    role=self._role,
                    provider=normalized.provider,
                    model=normalized.model,
                    tokens_in=normalized.usage.tokens_in,
                    tokens_out=normalized.usage.tokens_out,
                    cost_estimate=normalized.usage.cost_estimate,
                    latency_ms=normalized.latency_ms,
                    success=True,
                )
            )
            return normalized

        raise LLMTransientError("Exhausted transient retry attempts unexpectedly.")

    def complete(
        self,
        messages: list[Message],
        *,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Execute a completion request with schema validation, retries, and metrics."""
        effective_temp = self._role_cfg.temperature if temperature is None else temperature
        effective_max_tokens = min(
            self._role_cfg.max_tokens if max_tokens is None else max_tokens,
            self._model_spec.max_output_tokens,
        )

        working_messages = list(messages)
        native_schema: type[BaseModel] | None = None
        if response_schema is not None:
            if self._model_spec.supports_structured_output:
                native_schema = response_schema
            else:
                schema_json = json.dumps(response_schema.model_json_schema())
                working_messages.insert(
                    0,
                    Message(
                        role="system",
                        content=(
                            "Respond with valid JSON only, matching this JSON schema:\n"
                            f"{schema_json}"
                        ),
                    ),
                )

        max_schema_attempts = (
            self._loaded_config.app.retry.max_schema_retries + 1
            if response_schema is not None
            else 1
        )
        total_in = 0
        total_out = 0
        total_cost = 0.0
        total_latency = 0.0
        last_error: Exception | None = None

        for attempt in range(max_schema_attempts):
            response = self._call_with_transient_retries(
                messages=working_messages,
                tools=tools,
                native_schema=native_schema,
                temperature=effective_temp,
                max_tokens=effective_max_tokens,
            )
            total_in += response.usage.tokens_in
            total_out += response.usage.tokens_out
            total_cost = round(total_cost + response.usage.cost_estimate, 8)
            total_latency = round(total_latency + response.latency_ms, 2)

            if response_schema is None:
                return response

            try:
                parsed = _parse_structured_output(response.text, response_schema)
            except (ValidationError, ValueError) as exc:
                last_error = exc
                self._logger.warning(
                    "Structured output validation failed on attempt %d/%d for %s: %s",
                    attempt + 1,
                    max_schema_attempts,
                    response_schema.__name__,
                    exc,
                )
                if attempt + 1 >= max_schema_attempts:
                    break
                working_messages.append(Message(role="assistant", content=response.text))
                working_messages.append(
                    Message(
                        role="user",
                        content=(
                            "Your previous response did not match the required JSON schema.\n"
                            f"Validation error:\n{exc}\n\n"
                            "Return ONLY a valid JSON object that satisfies the schema."
                        ),
                    )
                )
                continue

            return response.model_copy(
                update={
                    "parsed": parsed,
                    "latency_ms": total_latency,
                    "usage": TokenUsage(
                        tokens_in=total_in,
                        tokens_out=total_out,
                        cost_estimate=total_cost,
                    ),
                }
            )

        raise LLMSchemaError(
            f"Output failed validation for schema {response_schema.__name__} "
            f"after {max_schema_attempts} attempt(s): {last_error}"
        )


def build_role_client(
    loaded_config: LoadedConfig,
    *,
    role: str,
    run_id: str,
    pr_id: str = "local",
    metrics: MetricsRecorder | None = None,
    adapter: ProviderAdapter | None = None,
) -> ManagedLLMClient:
    """Build a ManagedLLMClient for a configured role, instantiating its provider adapter."""
    if role not in loaded_config.app.roles:
        raise LLMPermanentError(f"Unknown agent role in config: '{role}'")

    role_cfg = loaded_config.app.roles[role]
    resolved_metrics = metrics or MetricsRecorder(db_path=loaded_config.app.metrics.db_path)

    if adapter is None:
        if role_cfg.provider == "google":
            from ai_review.llm.adapters.google import GoogleGeminiAdapter

            adapter = GoogleGeminiAdapter()
        else:
            raise LLMPermanentError(
                f"Provider adapter '{role_cfg.provider}' is not implemented yet."
            )

    return ManagedLLMClient(
        loaded_config=loaded_config,
        role=role,
        adapter=adapter,
        metrics=resolved_metrics,
        run_id=run_id,
        pr_id=pr_id,
    )
