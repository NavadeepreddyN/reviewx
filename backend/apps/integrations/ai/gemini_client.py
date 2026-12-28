"""Google Gemini provider client (native generateContent JSON mode)."""
import time
import requests
from .base import AIProviderClient, AIProviderError, AIProviderResponse, AIQuotaExceededError, AIRateLimitError, AITimeoutError

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiClient(AIProviderClient):
    provider_name = "gemini"

    def review_code(self, system_prompt: str, user_prompt: str) -> AIProviderResponse:
        start = time.monotonic()
        url = f"{GEMINI_BASE_URL}/{self.model}:generateContent"
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        except requests.Timeout as exc:
            raise AITimeoutError("Gemini request timed out.") from exc
        except requests.RequestException as exc:
            raise AIProviderError("Unable to reach Gemini API.") from exc

        elapsed_ms = int((time.monotonic() - start) * 1000)
        if resp.status_code == 429:
            body_lower = (resp.text or "").lower()
            if "quota" in body_lower or "resource_exhausted" in body_lower:
                raise AIQuotaExceededError("Gemini quota exhausted.")
            raise AIRateLimitError("Gemini rate limit exceeded.")
        if resp.status_code >= 400:
            raise AIProviderError(f"Gemini API returned HTTP {resp.status_code}.", status_code=502)

        try:
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise AIProviderError("Gemini returned no candidates.")
            parts = (candidates[0].get("content") or {}).get("parts") or []
            content = parts[0]["text"]
            usage = data.get("usageMetadata") or {}
        except AIProviderError:
            raise
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Gemini returned an unexpected response envelope.") from exc

        return AIProviderResponse(
            provider=self.provider_name,
            model=self.model,
            raw_text=content,
            prompt_tokens=usage.get("promptTokenCount"),
            completion_tokens=usage.get("candidatesTokenCount"),
            latency_ms=elapsed_ms,
        )
