"""Orchestrated AI review service persisting AIReview rows without breaking static analysis."""
import logging
from django.conf import settings

from analyzers.base import NormalizedFinding
from apps.analysis.models import AIReview
from .base import AIProviderError, AIQuotaExceededError, AIRateLimitError, AITimeoutError
from .factory import get_ai_client
from .validator import SYSTEM_PROMPT, build_redacted_prompt, validate_and_normalize_ai_response

logger = logging.getLogger(__name__)


def run_ai_review_for_analysis(
    analysis_run,
    file_map: dict[str, str],
    verified_findings: list[NormalizedFinding],
) -> list[NormalizedFinding]:
    """Execute optional AI-assisted review safely and persist an AIReview provenance row."""
    provider = getattr(settings, "AI_PROVIDER", "groq")
    model = getattr(settings, "AI_MODEL", "")

    if not getattr(settings, "AI_ENABLED", False) or not getattr(analysis_run.repository, "ai_review_enabled", False):
        AIReview.objects.create(
            analysis_run=analysis_run,
            provider=provider,
            model=model,
            status=AIReview.STATUS_DISABLED,
            summary="AI-assisted review is disabled for this environment or repository.",
        )
        return []

    if not getattr(settings, "AI_API_KEY", "") or not model:
        AIReview.objects.create(
            analysis_run=analysis_run,
            provider=provider,
            model=model,
            status=AIReview.STATUS_DISABLED,
            error_detail="AI_API_KEY or AI_MODEL is not configured on the backend.",
        )
        return []

    user_prompt, files_included, redactions = build_redacted_prompt(
        file_map=file_map,
        verified_findings=verified_findings,
        max_input_chars=int(getattr(settings, "AI_MAX_INPUT_CHARS", 24000)),
        max_files=int(getattr(settings, "AI_MAX_FILES_PER_REVIEW", 10)),
    )
    if files_included == 0:
        AIReview.objects.create(
            analysis_run=analysis_run,
            provider=provider,
            model=model,
            status=AIReview.STATUS_DISABLED,
            summary="No analyzable text files available for AI review.",
        )
        return []

    try:
        client = get_ai_client()
        response = client.review_code(SYSTEM_PROMPT, user_prompt)
        summary, recommendations, normalized = validate_and_normalize_ai_response(
            raw_text=response.raw_text,
            file_map=file_map,
            provider=response.provider,
        )
        AIReview.objects.create(
            analysis_run=analysis_run,
            provider=response.provider,
            model=response.model,
            status=AIReview.STATUS_COMPLETED,
            summary=summary,
            recommendations=recommendations,
            files_reviewed=files_included,
            redactions_applied=redactions,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            latency_ms=response.latency_ms,
        )
        return normalized
    except AIQuotaExceededError as exc:
        status_val, err_msg = AIReview.STATUS_QUOTA_EXCEEDED, exc.message
    except AIRateLimitError as exc:
        status_val, err_msg = AIReview.STATUS_RATE_LIMITED, exc.message
    except AITimeoutError as exc:
        status_val, err_msg = AIReview.STATUS_TIMEOUT, exc.message
    except (AIProviderError, ValueError) as exc:
        status_val, err_msg = AIReview.STATUS_FAILED, str(exc)

    logger.warning("AI review ended with status=%s for run=%s: %s", status_val, analysis_run.id, err_msg)
    AIReview.objects.create(
        analysis_run=analysis_run,
        provider=provider,
        model=model,
        status=status_val,
        files_reviewed=files_included,
        redactions_applied=redactions,
        error_detail=err_msg[:1000],
    )
    return []
