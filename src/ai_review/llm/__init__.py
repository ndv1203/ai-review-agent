"""Multi-provider LLM abstraction layer."""

from ai_review.llm.client import (
    LLMClient,
    ManagedLLMClient,
    ProviderAdapter,
    build_role_client,
)
from ai_review.llm.types import (
    LLMBudgetExceededError,
    LLMError,
    LLMPermanentError,
    LLMRateLimitError,
    LLMResponse,
    LLMSchemaError,
    LLMTransientError,
    Message,
    TokenUsage,
    ToolCall,
    ToolSpec,
)

__all__ = [
    "LLMBudgetExceededError",
    "LLMClient",
    "LLMError",
    "LLMPermanentError",
    "LLMRateLimitError",
    "LLMResponse",
    "LLMSchemaError",
    "LLMTransientError",
    "ManagedLLMClient",
    "Message",
    "ProviderAdapter",
    "TokenUsage",
    "ToolCall",
    "ToolSpec",
    "build_role_client",
]
