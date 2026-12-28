"""Phase 4 pure unit tests for Groq/Gemini AI adapters, secret redaction, and anti-hallucination validation."""
import json
from unittest.mock import MagicMock, patch
import pytest
import requests

from analyzers.base import NormalizedFinding
from apps.integrations.ai.base import AIProviderError, AIQuotaExceededError, AIRateLimitError, AITimeoutError
from apps.integrations.ai.factory import get_ai_client
from apps.integrations.ai.gemini_client import GeminiClient
from apps.integrations.ai.groq_client import GroqClient
from apps.integrations.ai.validator import build_redacted_prompt, validate_and_normalize_ai_response


class TestAIProviderFactoryAndClients:
    def test_factory_selects_groq_and_gemini(self):
        assert isinstance(get_ai_client(provider="groq", api_key="k1", model="llama-3.3-70b-versatile"), GroqClient)
        assert isinstance(get_ai_client(provider="gemini", api_key="k2", model="gemini-2.0-flash"), GeminiClient)
        with pytest.raises(AIProviderError, match="Unsupported AI_PROVIDER"):
            get_ai_client(provider="openai", api_key="k3", model="gpt-4o")

    def test_groq_client_success_and_error_handling(self):
        client = GroqClient(api_key="gsk_secretKeyTest123456", model="llama-3.3-70b-versatile")
        ok = MagicMock(status_code=200)
        ok.json.return_value = {
            "choices": [{"message": {"content": '{"summary":"Clean","suggestions":[]}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30},
        }
        with patch("apps.integrations.ai.groq_client.requests.post", return_value=ok) as mock_post:
            resp = client.review_code("sys", "user")
        assert resp.provider == "groq"
        assert resp.prompt_tokens == 120
        assert mock_post.call_args.kwargs["json"]["response_format"] == {"type": "json_object"}

        rate_resp = MagicMock(status_code=429, text="Too many requests")
        with patch("apps.integrations.ai.groq_client.requests.post", return_value=rate_resp):
            with pytest.raises(AIRateLimitError) as exc:
                client.review_code("sys", "user")
        assert "gsk_secretKeyTest123456" not in str(exc.value)

        quota_resp = MagicMock(status_code=429, text="insufficient quota remaining")
        with patch("apps.integrations.ai.groq_client.requests.post", return_value=quota_resp):
            with pytest.raises(AIQuotaExceededError):
                client.review_code("sys", "user")

        with patch("apps.integrations.ai.groq_client.requests.post", side_effect=requests.Timeout()):
            with pytest.raises(AITimeoutError):
                client.review_code("sys", "user")

    def test_gemini_client_success_and_error_handling(self):
        client = GeminiClient(api_key="gem_secretKeyTest", model="gemini-2.0-flash")
        ok = MagicMock(status_code=200)
        ok.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": '{"summary":"Looks good","suggestions":[]}'}]}}],
            "usageMetadata": {"promptTokenCount": 90, "candidatesTokenCount": 20},
        }
        with patch("apps.integrations.ai.gemini_client.requests.post", return_value=ok) as mock_post:
            resp = client.review_code("sys", "user")
        assert resp.provider == "gemini"
        assert resp.completion_tokens == 20
        assert mock_post.call_args.kwargs["headers"]["x-goog-api-key"] == "gem_secretKeyTest"
        assert mock_post.call_args.kwargs["json"]["generationConfig"]["responseMimeType"] == "application/json"

        rate_resp = MagicMock(status_code=429, text="RESOURCE_EXHAUSTED quota")
        with patch("apps.integrations.ai.gemini_client.requests.post", return_value=rate_resp):
            with pytest.raises(AIQuotaExceededError):
                client.review_code("sys", "user")


class TestRedactionAndAntiHallucination:
    def test_prompt_redacts_secrets_and_respects_budget(self):
        fake_token = "ghp_" + "9876543210AbCdEf" * 2
        file_map = {
            "a.py": f"SECRET = '{fake_token}'\nprint('ok')\n",
            "b.py": "x = 1\n" * 500,
            "c.py": "y = 2\n",
        }
        verified = [NormalizedFinding("Unused", "d", "low", "style", "static_analyzer", "ruff", file_path="a.py", line_number=2)]
        prompt, included, redactions = build_redacted_prompt(file_map, verified, max_input_chars=1500, max_files=2)
        assert fake_token not in prompt
        assert "[REDACTED_SECRET]" in prompt
        assert redactions >= 1
        assert included <= 2

    def test_validator_drops_unknown_files_and_nulls_hallucinated_lines(self):
        file_map = {"app/views.py": "line1\nline2\nline3\nline4\nline5\n"}
        ai_json = json.dumps(
            {
                "summary": "Review completed.",
                "suggestions": [
                    {
                        "title": "Valid grounded suggestion",
                        "description": "Consider adding error handling.",
                        "file_path": "app/views.py",
                        "start_line": 2,
                        "end_line": 4,
                        "severity": "medium",
                        "category": "maintainability",
                        "evidence": "line2",
                        "remediation": "Wrap in try/except.",
                    },
                    {
                        "title": "Out-of-bounds line suggestion",
                        "description": "Hallucinated line number must be nulled.",
                        "file_path": "app/views.py",
                        "start_line": 999,
                        "end_line": 1005,
                        "severity": "high",
                        "category": "bug",
                    },
                    {
                        "title": "Non-existent file suggestion",
                        "description": "Should be discarded.",
                        "file_path": "ghost/missing.py",
                        "start_line": 1,
                        "severity": "critical",
                        "category": "security",
                    },
                ],
            }
        )
        summary, recs, normalized = validate_and_normalize_ai_response(ai_json, file_map, provider="groq")
        assert summary == "Review completed."
        assert len(recs) == 2
        assert len(normalized) == 2

        # First is grounded
        assert recs[0]["location_verified"] is True
        assert recs[0]["start_line"] == 2
        assert normalized[0].source_type == "ai_suggestion"
        assert normalized[0].is_verified is False

        # Second has hallucinated line nulled out (never invented)
        assert recs[1]["location_verified"] is False
        assert recs[1]["start_line"] is None
        assert recs[1]["end_line"] is None
        assert normalized[1].line_number is None

    def test_validator_rejects_malformed_json(self):
        with pytest.raises(ValueError, match="valid JSON"):
            validate_and_normalize_ai_response("not json at all", {"a.py": "x=1"}, "groq")
