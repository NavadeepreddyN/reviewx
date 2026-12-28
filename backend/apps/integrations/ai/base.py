"""Abstract provider contract and typed errors for ReviewX AI-assisted code review."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


class AIProviderError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class AIRateLimitError(AIProviderError):
    def __init__(self, message: str = "AI provider rate limit reached."):
        super().__init__(message, status_code=429)


class AIQuotaExceededError(AIProviderError):
    def __init__(self, message: str = "AI provider quota exhausted."):
        super().__init__(message, status_code=429)


class AITimeoutError(AIProviderError):
    def __init__(self, message: str = "AI provider request timed out."):
        super().__init__(message, status_code=504)


@dataclass
class AIProviderResponse:
    provider: str
    model: str
    raw_text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: int = 0


class AIProviderClient(ABC):
    """Unified interface implemented by distinct provider-specific clients (Groq, Gemini)."""

    provider_name: str = ""

    def __init__(self, api_key: str, model: str, timeout: int = 30):
        if not api_key:
            raise AIProviderError("AI_API_KEY is not configured.", status_code=500)
        if not model:
            raise AIProviderError("AI_MODEL is not configured.", status_code=500)
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @abstractmethod
    def review_code(self, system_prompt: str, user_prompt: str) -> AIProviderResponse:
        raise NotImplementedError
