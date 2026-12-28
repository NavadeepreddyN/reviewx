from .models import AuditEvent

REDACTED_KEYS = {"password", "token", "secret", "api_key", "authorization", "cookie", "access_token", "refresh_token"}


def _scrub_metadata(data):
    if not isinstance(data, dict):
        return {}
    cleaned = {}
    for k, v in data.items():
        if any(s in str(k).lower() for s in REDACTED_KEYS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = _scrub_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


def _get_client_ip(request):
    if not request:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    action: str,
    organization=None,
    actor=None,
    actor_type: str = "user",
    target_type: str = "",
    target_id: str = "",
    metadata: dict | None = None,
    request=None,
) -> AuditEvent:
    """Record an immutable audit event with sensitive keys automatically redacted."""
    return AuditEvent.objects.create(
        organization=organization,
        actor=actor if actor and getattr(actor, "is_authenticated", False) else None,
        actor_type=actor_type,
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id else "",
        metadata=_scrub_metadata(metadata or {}),
        ip_address=_get_client_ip(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request else ""),
    )
