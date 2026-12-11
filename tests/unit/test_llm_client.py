"""Unit tests for ManagedLLMClient, structured output retries, backoff, budget, and metrics."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, Field

from ai_review.config import load_config
from ai_review.llm.client import ManagedLLMClient
from ai_review.llm.types import (
    LLMBudgetExceededError,
    LLMPermanentError,
    LLMRateLimitError,
    LLMResponse,
    LLMSchemaError,
    Message,
    TokenUsage,
    ToolSpec,
)
from ai_review.logging_utils import configure_logging
from ai_review.metrics.tracker import MetricsRecorder

REPO_ROOT = Path(__file__).resolve().parents[2]


class SampleVerdict(BaseModel):
    summary: str = Field(min_length=1)
    score: int = Field(ge=1, le=5)


class FakeAdapter:
    """Deterministic fake ProviderAdapter for testing ManagedLLMClient."""

    provider = "google"

    def __init__(self, outcomes: list[LLMResponse | Exception]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        model: str,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        self.calls.append(
            {
                "model": model,
                "messages": list(messages),
                "tools": tools,
                "response_schema": response_schema,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _make_response(
    text: str,
    *,
    model: str = "gemini-3.5-flash-lite",
    tokens_in: int = 100,
    tokens_out: int = 50,
) -> LLMResponse:
    return LLMResponse(
        text=text,
        usage=TokenUsage(tokens_in=tokens_in, tokens_out=tokens_out),
        latency_ms=42.5,
        model=model,
        provider="google",
    )


def test_structured_output_validates_and_records_metrics_and_logs(tmp_path: Path) -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    db_path = tmp_path / "metrics.sqlite3"
    recorder = MetricsRecorder(db_path=db_path)
    log_buf = io.StringIO()
    configure_logging(level="INFO", json_format=True, stream=log_buf)

    adapter = FakeAdapter([_make_response('{"summary": "Looks good", "score": 5}')])
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-m1-test",
        pr_id="pr-101",
    )

    resp = client.complete(
        [Message(role="user", content="Evaluate this")],
        response_schema=SampleVerdict,
    )

    assert isinstance(resp.parsed, SampleVerdict)
    assert resp.parsed.summary == "Looks good"
    assert resp.parsed.score == 5
    assert resp.usage.tokens_in == 100
    assert resp.usage.tokens_out == 50
    assert resp.usage.cost_estimate > 0.0

    rows = recorder.list_metrics(run_id="run-m1-test")
    assert len(rows) == 1
    assert rows[0].provider == "google"
    assert rows[0].model == loaded.app.roles["finder"].model
    assert rows[0].role == "finder"
    assert rows[0].tokens_in == 100
    assert rows[0].tokens_out == 50
    assert rows[0].cost_estimate == resp.usage.cost_estimate
    assert rows[0].latency_ms == 42.5

    log_record = json.loads(log_buf.getvalue().strip().splitlines()[-1])
    assert log_record["run_id"] == "run-m1-test"
    assert log_record["pr_id"] == "pr-101"
    assert log_record["tokens_in"] == 100
    assert log_record["tokens_out"] == 50
    assert log_record["cost_estimate"] == resp.usage.cost_estimate
    recorder.close()


def test_structured_output_retries_with_validation_error_and_accumulates_usage() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    recorder = MetricsRecorder(":memory:")
    adapter = FakeAdapter(
        [
            _make_response('{"summary": "Bad score", "score": 99}', tokens_in=100, tokens_out=20),
            _make_response(
                '```json\n{"summary": "Fixed score", "score": 4}\n```',
                tokens_in=150,
                tokens_out=30,
            ),
        ]
    )
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-retry",
    )

    resp = client.complete(
        [Message(role="user", content="Score it")],
        response_schema=SampleVerdict,
    )

    assert isinstance(resp.parsed, SampleVerdict)
    assert resp.parsed.score == 4
    assert resp.usage.tokens_in == 250
    assert resp.usage.tokens_out == 50
    assert len(adapter.calls) == 2
    retry_prompt = adapter.calls[1]["messages"][-1].content
    assert "Validation error:" in retry_prompt
    recorder.close()


def test_structured_output_raises_schema_error_after_max_retries() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    loaded.app.retry.max_schema_retries = 1
    recorder = MetricsRecorder(":memory:")
    adapter = FakeAdapter(
        [
            _make_response("not json"),
            _make_response('{"summary": "", "score": 0}'),
        ]
    )
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-fail-schema",
    )

    with pytest.raises(LLMSchemaError, match="after 2 attempt"):
        client.complete(
            [Message(role="user", content="Score it")],
            response_schema=SampleVerdict,
        )
    assert len(adapter.calls) == 2
    recorder.close()


def test_rate_limit_retries_with_exponential_backoff() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    loaded.app.retry.max_transient_retries = 2
    loaded.app.retry.backoff_base_seconds = 0.5
    loaded.app.retry.backoff_max_seconds = 10.0

    recorder = MetricsRecorder(":memory:")
    sleeps: list[float] = []
    adapter = FakeAdapter(
        [
            LLMRateLimitError("429 quota", retry_after_seconds=2.0),
            LLMRateLimitError("429 quota"),
            _make_response("recovered"),
        ]
    )
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-backoff",
        sleep_fn=sleeps.append,
    )

    resp = client.complete([Message(role="user", content="Ping")])
    assert resp.text == "recovered"
    assert sleeps == [2.0, 1.0]
    rows = recorder.list_metrics(run_id="run-backoff")
    assert [r.success for r in rows] == [False, False, True]
    recorder.close()


def test_permanent_error_does_not_retry() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    recorder = MetricsRecorder(":memory:")
    sleeps: list[float] = []
    adapter = FakeAdapter([LLMPermanentError("401 unauthorized")])
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-perm",
        sleep_fn=sleeps.append,
    )

    with pytest.raises(LLMPermanentError, match="401 unauthorized"):
        client.complete([Message(role="user", content="Ping")])
    assert len(adapter.calls) == 1
    assert sleeps == []
    recorder.close()


def test_budget_limit_stops_calls_when_exceeded() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    loaded.app.limits.max_tokens_per_pr = 120
    recorder = MetricsRecorder(":memory:")
    adapter = FakeAdapter(
        [
            _make_response("first", tokens_in=80, tokens_out=50),
            _make_response("second"),
        ]
    )
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-budget",
        pr_id="pr-limited",
    )

    client.complete([Message(role="user", content="Call 1")])
    with pytest.raises(LLMBudgetExceededError, match="pr-limited"):
        client.complete([Message(role="user", content="Call 2")])
    assert len(adapter.calls) == 1
    recorder.close()


def test_non_native_structured_output_injects_schema_prompt() -> None:
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    finder_model = loaded.app.roles["finder"].model
    loaded.registry.models["google"][finder_model].supports_structured_output = False
    recorder = MetricsRecorder(":memory:")
    adapter = FakeAdapter([_make_response('{"summary": "Prompted JSON", "score": 3}')])
    client = ManagedLLMClient(
        loaded_config=loaded,
        role="finder",
        adapter=adapter,
        metrics=recorder,
        run_id="run-fallback-json",
    )

    resp = client.complete(
        [Message(role="user", content="Score it")],
        response_schema=SampleVerdict,
    )
    assert isinstance(resp.parsed, SampleVerdict)
    assert adapter.calls[0]["response_schema"] is None
    assert adapter.calls[0]["messages"][0].role == "system"
    assert "JSON schema" in adapter.calls[0]["messages"][0].content
    recorder.close()


def test_no_provider_sdk_imported_outside_adapters() -> None:
    src_root = REPO_ROOT / "src" / "ai_review"
    adapters_dir = src_root / "llm" / "adapters"
    offenders: list[str] = []

    for py_file in src_root.rglob("*.py"):
        if adapters_dir in py_file.parents:
            continue
        source = py_file.read_text(encoding="utf-8")
        if "from google" in source or "import google" in source:
            offenders.append(str(py_file.relative_to(REPO_ROOT)))

    assert offenders == []
