from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import get_settings
from app.models import AdminUser


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return pwd_context.verify(password, password_hash)


def new_target_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    settings = get_settings()
    return hmac.new(settings.app_secret_key.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_ip(ip: str | None) -> str:
    settings = get_settings()
    value = ip or "unknown"
    return hmac.new(settings.app_secret_key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def create_admin_access_token(admin: AdminUser) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": admin.id,
        "email": admin.email,
        "role": admin.role,
        "typ": "admin_session",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_exp_minutes)).timestamp())
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm="HS256")


def decode_admin_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(
        token,
        settings.app_secret_key,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer
    )


def create_mfa_challenge(admin: AdminUser) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": admin.id,
        "typ": "mfa_challenge",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=5)).timestamp())
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm="HS256")


def decode_mfa_challenge(challenge_id: str) -> str:
    payload = decode_admin_access_token(challenge_id)
    if payload.get("typ") != "mfa_challenge":
        raise JWTError("Invalid challenge type")
    return str(payload["sub"])


def create_totp_secret() -> str:
    return pyotp.random_base32()


def totp_provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Safe Phishing Simulator")


def verify_totp(secret: str | None, code: str) -> bool:
    if not secret:
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def constant_time_allowed_email(email: str, allowed_emails: set[str], allowed_domains: set[str]) -> bool:
    normalized = email.strip().lower()
    if not allowed_emails and not allowed_domains:
        return True
    email_allowed = any(hmac.compare_digest(normalized, item) for item in allowed_emails)
    domain = normalized.rsplit("@", 1)[-1] if "@" in normalized else ""
    domain_allowed = any(hmac.compare_digest(domain, item) for item in allowed_domains)
    return email_allowed or domain_allowed
