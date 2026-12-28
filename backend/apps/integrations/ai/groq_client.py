"""Groq provider client (OpenAI-compatible Chat Completions JSON mode)."""
import time
import requests
from .base import AIProviderClient, AIProviderError, AIProviderResponse, AIQuotaExceededError, AIRateLimitError, AITimeoutError

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqClient(AIProviderClient):
    provider_name = "groq"

    def review_code(self, system_prompt: str, user_prompt: str) -> AIProviderResponse:
        start = time.monotonic()
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = requests.post(GROQ_CHAT_URL, headers=headers, json=payload, timeout=self.timeout)
        except requests.Timeout as exc:
            raise AITimeoutError("Groq request timed out.") from exc
        except requests.RequestException as exc:
            raise AIProviderError("Unable to reach Groq API.") from exc

        elapsed_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code == 429:
            body_lower = (resp.text or "").lower()
            if "quota" in body_lower or "insufficient" in body_lower:
                raise AIQuotaExceededError("Groq quota exceeded.")
            raise AIRateLimitError("Groq rate limit exceeded.")
        if resp.status_code >= 400:
            raise AIProviderError(f"Groq API returned HTTP {resp.status_code}.", status_code=502)

        try:
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Groq returned an unexpected response envelope.") from exc

        return AIProviderResponse(
            provider=self.provider_name,
            model=self.model,
            raw_text=content,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            latency_ms=elapsed_ms,
        )
