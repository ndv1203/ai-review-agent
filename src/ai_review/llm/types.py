"""Normalized types and error hierarchy for the LLM abstraction layer."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class LLMError(Exception):
    """Base error raised by the LLM layer."""


class LLMTransientError(LLMError):
    """Retryable provider error (network timeouts, 5xx responses, transient overload)."""


class LLMRateLimitError(LLMTransientError):
    """Provider rate-limit or quota error (HTTP 429 / RESOURCE_EXHAUSTED)."""

    def __init__(self, message: str, *, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class LLMPermanentError(LLMError):
    """Non-retryable provider error (invalid request, authentication, unknown model)."""


class LLMSchemaError(LLMError):
    """Raised when structured output fails pydantic validation after all retries."""


class LLMBudgetExceededError(LLMError):
    """Raised when cumulative PR token usage reaches or exceeds limits.max_tokens_per_pr."""


class Message(BaseModel):
    """Provider-agnostic chat message."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None
    tool_call_id: str | None = None


class ToolSpec(BaseModel):
    """Provider-agnostic tool definition using JSON Schema parameters."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ToolCall(BaseModel):
    """Normalized tool invocation returned by an LLM."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    """Token counts and estimated USD cost for an LLM call."""

    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_estimate: float = Field(default=0.0, ge=0.0)

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out


class LLMResponse(BaseModel):
    """Normalized response returned by LLMClient.complete."""

    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    parsed: Any | None = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(default=0.0, ge=0.0)
    model: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    raw: Any | None = None
