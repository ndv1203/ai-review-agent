"""Integration tests for GoogleGeminiAdapter (mocked by default; live test opt-in)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel, Field

from ai_review.config import load_config
from ai_review.llm.adapters.google import GoogleGeminiAdapter
from ai_review.llm.client import build_role_client
from ai_review.llm.types import (
    LLMPermanentError,
    LLMRateLimitError,
    LLMTransientError,
    Message,
    ToolSpec,
)
from ai_review.metrics.tracker import MetricsRecorder

REPO_ROOT = Path(__file__).resolve().parents[2]


class TinyPing(BaseModel):
    status: str = Field(min_length=1)
    ok: bool


class _MockModelsAPI:
    def __init__(self, result: Any | Exception) -> None:
        self._result = result
        self.last_call: dict[str, Any] | None = None

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.last_call = {"model": model, "contents": contents, "config": config}
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class _MockGenAIClient:
    def __init__(self, result: Any | Exception) -> None:
        self.models = _MockModelsAPI(result)


def test_google_adapter_translates_request_and_response() -> None:
    fake_raw = SimpleNamespace(
        text='{"status": "ready", "ok": true}',
        function_calls=[SimpleNamespace(id="fc-1", name="read_file", args={"path": "README.md"})],
        usage_metadata=SimpleNamespace(
            prompt_token_count=120,
            candidates_token_count=30,
            thoughts_token_count=10,
        ),
    )
    mock_sdk = _MockGenAIClient(fake_raw)
    adapter = GoogleGeminiAdapter(client=mock_sdk)

    resp = adapter.generate(
        model="gemini-2.5-flash",
        messages=[
            Message(role="system", content="You are a reviewer."),
            Message(role="user", content="Check status."),
            Message(role="assistant", content="Checking."),
            Message(role="tool", name="read_file", content="file contents"),
        ],
        tools=[
            ToolSpec(
                name="read_file",
                description="Read a file",
                parameters={"type": "object", "properties": {"path": {"type": "string"}}},
            )
        ],
        response_schema=TinyPing,
        temperature=0.0,
        max_tokens=512,
    )

    assert resp.provider == "google"
    assert resp.model == "gemini-2.5-flash"
    assert resp.text == '{"status": "ready", "ok": true}'
    assert resp.usage.tokens_in == 120
    assert resp.usage.tokens_out == 40
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "read_file"
    assert resp.tool_calls[0].arguments == {"path": "README.md"}

    assert mock_sdk.models.last_call is not None
    sent_cfg = mock_sdk.models.last_call["config"]
    assert sent_cfg.system_instruction == "You are a reviewer."
    assert sent_cfg.response_mime_type == "application/json"
    assert sent_cfg.response_schema is TinyPing
    assert sent_cfg.max_output_tokens == 512
    assert len(sent_cfg.tools) == 1


def test_google_adapter_end_to_end_via_build_role_client(tmp_path: Path) -> None:
    fake_raw = SimpleNamespace(
        text='{"status": "ok", "ok": true}',
        function_calls=[],
        usage_metadata=SimpleNamespace(
            prompt_token_count=200,
            candidates_token_count=25,
            thoughts_token_count=0,
        ),
    )
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    recorder = MetricsRecorder(db_path=tmp_path / "m1.sqlite3")
    adapter = GoogleGeminiAdapter(client=_MockGenAIClient(fake_raw))
    client = build_role_client(
        loaded,
        role="finder",
        run_id="run-e2e-mock",
        pr_id="pr-1",
        metrics=recorder,
        adapter=adapter,
    )

    resp = client.complete(
        [Message(role="user", content="Return status ok")],
        response_schema=TinyPing,
    )
    assert isinstance(resp.parsed, TinyPing)
    assert resp.parsed.ok is True
    assert resp.usage.tokens_in == 200
    assert resp.usage.tokens_out == 25
    assert resp.usage.cost_estimate > 0.0
    assert len(recorder.list_metrics(run_id="run-e2e-mock")) == 1
    recorder.close()


def test_google_adapter_maps_api_errors() -> None:
    rate_err = genai_errors.APIError(
        429,
        {
            "error": {
                "message": "Quota exceeded. Please retry in 12.5s.",
                "status": "RESOURCE_EXHAUSTED",
            }
        },
    )
    with pytest.raises(LLMRateLimitError) as exc_info:
        GoogleGeminiAdapter(client=_MockGenAIClient(rate_err)).generate(
            model="gemini-2.5-flash",
            messages=[Message(role="user", content="hi")],
        )
    assert exc_info.value.retry_after_seconds == 12.5

    server_err = genai_errors.APIError(
        503,
        {"error": {"message": "Service unavailable", "status": "UNAVAILABLE"}},
    )
    with pytest.raises(LLMTransientError):
        GoogleGeminiAdapter(client=_MockGenAIClient(server_err)).generate(
            model="gemini-2.5-flash",
            messages=[Message(role="user", content="hi")],
        )

    auth_err = genai_errors.APIError(
        401,
        {"error": {"message": "API key invalid", "status": "UNAUTHENTICATED"}},
    )
    with pytest.raises(LLMPermanentError):
        GoogleGeminiAdapter(client=_MockGenAIClient(auth_err)).generate(
            model="gemini-2.5-flash",
            messages=[Message(role="user", content="hi")],
        )


def test_google_adapter_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("ai_review.llm.adapters.google.load_dotenv", lambda **_: False)
    with pytest.raises(LLMPermanentError, match="GEMINI_API_KEY"):
        GoogleGeminiAdapter()


@pytest.mark.real_llm
def test_google_adapter_live_structured_output(tmp_path: Path) -> None:
    """Opt-in live test calling real Gemini API using GEMINI_API_KEY from env/.env."""
    loaded = load_config(REPO_ROOT / "config.yaml", REPO_ROOT / "models.yaml")
    recorder = MetricsRecorder(db_path=tmp_path / "live.sqlite3")
    client = build_role_client(
        loaded,
        role="finder",
        run_id="run-m1-live",
        pr_id="live-smoke",
        metrics=recorder,
    )

    resp = client.complete(
        [Message(role="user", content="Respond with status='ok' and ok=true.")],
        response_schema=TinyPing,
        max_tokens=128,
    )
    assert isinstance(resp.parsed, TinyPing)
    assert resp.parsed.ok is True
    assert resp.usage.tokens_in > 0
    assert resp.usage.tokens_out > 0
    assert resp.usage.cost_estimate > 0.0
    rows = recorder.list_metrics(run_id="run-m1-live")
    assert len(rows) == 1
    print(
        f"\n[real_llm] model={resp.model} tokens_in={resp.usage.tokens_in} "
        f"tokens_out={resp.usage.tokens_out} cost_est=${resp.usage.cost_estimate:.6f} "
        f"latency_ms={resp.latency_ms} parsed={resp.parsed.model_dump_json()}"
    )
    recorder.close()
