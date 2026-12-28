"""Fernet field encryption helper for secrets stored at rest (GitHub tokens, webhook secrets)."""
import base64
import hashlib
import logging
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

logger = logging.getLogger(__name__)


def _derive_fernet() -> Fernet:
    raw_key = getattr(settings, "FIELD_ENCRYPTION_KEY", "") or ""
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ValueError(
                "FIELD_ENCRYPTION_KEY must be a valid 32-byte url-safe base64 Fernet key."
            ) from exc

    # Development-only deterministic fallback derived from SECRET_KEY.
    # Production settings enforce a dedicated FIELD_ENCRYPTION_KEY.
    logger.warning(
        "FIELD_ENCRYPTION_KEY is not set; deriving encryption key from SECRET_KEY for local development."
    )
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _derive_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _derive_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored secret. Verify FIELD_ENCRYPTION_KEY.") from exc


def mask_secret(plaintext: str) -> str:
    """Return a non-sensitive masked display hint (e.g., ghp_••••1234)."""
    if not plaintext:
        return ""
    cleaned = plaintext.strip()
    if len(cleaned) <= 8:
        return "••••"
    prefix = cleaned[:4] if "_" in cleaned[:5] else ""
    suffix = cleaned[-4:]
    return f"{prefix}••••{suffix}"
