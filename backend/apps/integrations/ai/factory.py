"""Factory resolving the configured AI provider adapter strictly from backend settings."""
from django.conf import settings
from .base import AIProviderClient, AIProviderError
from .gemini_client import GeminiClient
from .groq_client import GroqClient


def get_ai_client(
    provider: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: int | None = None,
) -> AIProviderClient:
    selected = (provider or getattr(settings, "AI_PROVIDER", "groq") or "groq").strip().lower()
    key = api_key if api_key is not None else getattr(settings, "AI_API_KEY", "")
    mdl = model if model is not None else getattr(settings, "AI_MODEL", "")
    tmo = timeout if timeout is not None else int(getattr(settings, "AI_TIMEOUT_SECONDS", 30))

    if selected == "groq":
        return GroqClient(api_key=key, model=mdl, timeout=tmo)
    if selected == "gemini":
        return GeminiClient(api_key=key, model=mdl, timeout=tmo)
    raise AIProviderError(f"Unsupported AI_PROVIDER '{selected}'. Expected 'groq' or 'gemini'.", status_code=500)
