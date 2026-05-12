from __future__ import annotations

import json
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from jose import jwt
from redis import Redis

from app.config import get_settings
from app.security import constant_time_allowed_email


OIDC_STATE_PREFIX = "oidc:state:"


def _redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)


def discovery(provider: dict[str, str]) -> dict:
    response = httpx.get(f"{provider['authority'].rstrip('/')}/.well-known/openid-configuration", timeout=10)
    response.raise_for_status()
    return response.json()


def start_oidc_login(provider_name: str) -> str:
    settings = get_settings()
    provider = settings.oidc_provider(provider_name)
    metadata = discovery(provider)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    _redis().setex(
        f"{OIDC_STATE_PREFIX}{state}",
        int(timedelta(minutes=10).total_seconds()),
        json.dumps({"provider": provider_name, "nonce": nonce})
    )
    callback = f"{settings.api_public_url.rstrip('/')}/api/v1/auth/oidc/{provider_name}/callback"
    params = {
        "client_id": provider["client_id"],
        "response_type": "code",
        "redirect_uri": callback,
        "scope": provider["scope"],
        "state": state,
        "nonce": nonce,
        "prompt": "select_account"
    }
    return f"{metadata['authorization_endpoint']}?{urlencode(params)}"


def complete_oidc_login(provider_name: str, state: str, code: str) -> dict:
    settings = get_settings()
    raw_state = _redis().get(f"{OIDC_STATE_PREFIX}{state}")
    if not raw_state:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC state expired or invalid")
    state_data = json.loads(raw_state)
    if state_data.get("provider") != provider_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OIDC provider mismatch")

    provider = settings.oidc_provider(provider_name)
    metadata = discovery(provider)
    callback = f"{settings.api_public_url.rstrip('/')}/api/v1/auth/oidc/{provider_name}/callback"
    token_response = httpx.post(
        metadata["token_endpoint"],
        data={
            "grant_type": "authorization_code",
            "client_id": provider["client_id"],
            "client_secret": provider["client_secret"],
            "code": code,
            "redirect_uri": callback
        },
        headers={"content-type": "application/x-www-form-urlencoded"},
        timeout=10
    )
    token_response.raise_for_status()
    id_token = token_response.json().get("id_token")
    if not id_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OIDC provider did not return an ID token")

    jwks = httpx.get(metadata["jwks_uri"], timeout=10).json()
    header = jwt.get_unverified_header(id_token)
    key = next((item for item in jwks["keys"] if item.get("kid") == header.get("kid")), None)
    if not key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OIDC signing key not found")
    claims = jwt.decode(
        id_token,
        key,
        algorithms=[header.get("alg", "RS256")],
        audience=provider["client_id"],
        issuer=metadata["issuer"],
        options={"verify_at_hash": False}
    )
    if claims.get("nonce") != state_data.get("nonce"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OIDC nonce mismatch")
    email = str(claims.get("email") or claims.get("preferred_username") or "").lower()
    if not email:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="OIDC identity has no email")
    if not constant_time_allowed_email(email, settings.allowed_admin_email_list, settings.allowed_admin_domain_list):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="OIDC admin email is not allowed")
    return {
        "email": email,
        "display_name": claims.get("name") or email,
        "subject": claims.get("sub"),
        "provider": provider_name
    }
