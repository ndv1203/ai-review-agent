"""Google Gemini adapter translating between LLMClient types and google-genai SDK."""

from __future__ import annotations

import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

from ai_review.llm.types import (
    LLMPermanentError,
    LLMRateLimitError,
    LLMResponse,
    LLMTransientError,
    Message,
    TokenUsage,
    ToolCall,
    ToolSpec,
)

_RETRY_AFTER_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def _extract_retry_after(message: str) -> float | None:
    match = _RETRY_AFTER_RE.search(message)
    if match:
        return float(match.group(1))
    return None


def _translate_api_error(exc: genai_errors.APIError) -> Exception:
    code = getattr(exc, "code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    msg = str(getattr(exc, "message", "") or exc)
    summary = f"Google Gemini API error (code={code}, status={status}): {msg}"

    if code == 429 or status == "RESOURCE_EXHAUSTED":
        return LLMRateLimitError(summary, retry_after_seconds=_extract_retry_after(msg))
    if code in (408, 500, 502, 503, 504) or (isinstance(code, int) and code >= 500):
        return LLMTransientError(summary)
    return LLMPermanentError(summary)


def _build_contents_and_system(
    messages: list[Message],
) -> tuple[list[genai_types.Content], str | None]:
    system_parts: list[str] = []
    contents: list[genai_types.Content] = []

    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
        elif msg.role == "user":
            contents.append(
                genai_types.Content(
                    role="user",
                    parts=[genai_types.Part.from_text(text=msg.content)],
                )
            )
        elif msg.role == "assistant":
            contents.append(
                genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text=msg.content)],
                )
            )
        elif msg.role == "tool":
            contents.append(
                genai_types.Content(
                    role="user",
                    parts=[
                        genai_types.Part.from_function_response(
                            name=msg.name or "tool",
                            response={"result": msg.content},
                        )
                    ],
                )
            )

    system_instruction = "\n\n".join(system_parts) if system_parts else None
    return contents, system_instruction


def _build_tools(tools: list[ToolSpec] | None) -> list[genai_types.Tool] | None:
    if not tools:
        return None
    declarations = [
        genai_types.FunctionDeclaration(
            name=tool.name,
            description=tool.description,
            parameters_json_schema=tool.parameters or {"type": "object", "properties": {}},
        )
        for tool in tools
    ]
    return [genai_types.Tool(function_declarations=declarations)]


def _extract_tool_calls(raw_response: Any) -> list[ToolCall]:
    calls: list[ToolCall] = []
    raw_calls = getattr(raw_response, "function_calls", None) or []
    for idx, fn_call in enumerate(raw_calls):
        name = getattr(fn_call, "name", None)
        if not name:
            continue
        call_id = getattr(fn_call, "id", None) or f"call-{idx}"
        raw_args = getattr(fn_call, "args", None)
        args = dict(raw_args) if isinstance(raw_args, dict) else {}
        calls.append(ToolCall(id=str(call_id), name=str(name), arguments=args))
    return calls


def _extract_usage(raw_response: Any) -> TokenUsage:
    usage_meta = getattr(raw_response, "usage_metadata", None)
    if usage_meta is None:
        return TokenUsage()
    tokens_in = int(getattr(usage_meta, "prompt_token_count", None) or 0)
    candidates_out = int(getattr(usage_meta, "candidates_token_count", None) or 0)
    thoughts_out = int(getattr(usage_meta, "thoughts_token_count", None) or 0)
    tokens_out = candidates_out + thoughts_out
    return TokenUsage(tokens_in=tokens_in, tokens_out=tokens_out, cost_estimate=0.0)


class GoogleGeminiAdapter:
    """Thin format-translation adapter for the Google Gemini API (D-009, D-019)."""

    provider = "google"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        if client is not None:
            self._client = client
            return

        load_dotenv(override=False)
        resolved_key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY")
        if not resolved_key:
            raise LLMPermanentError(
                "GEMINI_API_KEY is not set. Add it to your environment or local .env file."
            )
        self._client = genai.Client(api_key=resolved_key)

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
        """Translate inputs to google-genai, execute one request, and normalize output."""
        contents, system_instruction = _build_contents_and_system(messages)
        if not contents:
            raise LLMPermanentError("At least one non-system message is required for Gemini.")

        config_kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_output_tokens": max_tokens,
        }
        if system_instruction is not None:
            config_kwargs["system_instruction"] = system_instruction

        translated_tools = _build_tools(tools)
        if translated_tools is not None:
            config_kwargs["tools"] = translated_tools

        if response_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = response_schema

        gen_config = genai_types.GenerateContentConfig(**config_kwargs)

        started = time.perf_counter()
        try:
            raw_response = self._client.models.generate_content(
                model=model,
                contents=contents,
                config=gen_config,
            )
        except genai_errors.APIError as exc:
            raise _translate_api_error(exc) from exc
        except (TimeoutError, ConnectionError) as exc:
            raise LLMTransientError(f"Transient network error calling Gemini: {exc}") from exc
        except Exception as exc:
            raise LLMPermanentError(f"Unexpected error calling Gemini: {exc}") from exc

        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        text = getattr(raw_response, "text", None) or ""

        return LLMResponse(
            text=text,
            tool_calls=_extract_tool_calls(raw_response),
            parsed=None,
            usage=_extract_usage(raw_response),
            latency_ms=latency_ms,
            model=model,
            provider=self.provider,
            raw=raw_response,
        )
