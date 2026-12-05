"""API-key authentication for management endpoints.

Keys are random 32-byte tokens shown once at creation; only a SHA-256 hash and
a short display prefix are stored.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models import ApiKey

KEY_PREFIX = "cp_"


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_key() -> tuple[str, str, str]:
    """Return (raw_key, display_prefix, hash)."""
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[:10], hash_key(raw)


def require_admin(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> str:
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-API-Key header", headers={"WWW-Authenticate": "ApiKey"})
    admin = get_settings().admin_token
    if admin and hmac.compare_digest(x_api_key, admin):
        return "env-admin"
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(x_api_key), ApiKey.revoked_at.is_(None)))
    if key is None or "admin" not in (key.scopes or []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid or insufficient API key")
    key.last_used_at = datetime.now(UTC)
    db.commit()
    return key.prefix
