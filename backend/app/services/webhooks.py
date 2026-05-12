from __future__ import annotations

import hashlib
import hmac
import json

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Event, WebhookEndpoint


def _signature(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def deliver_webhook(endpoint: WebhookEndpoint, payload: dict) -> tuple[bool, str]:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    headers = {
        "content-type": "application/json",
        "x-simulation-signature": f"sha256={_signature(endpoint.secret, body)}",
        "x-simulation-source": "safe-phishing-simulator"
    }
    try:
        response = httpx.post(
            endpoint.url,
            content=body,
            headers=headers,
            timeout=get_settings().webhook_timeout_seconds
        )
        return response.status_code < 300, f"HTTP {response.status_code}"
    except httpx.HTTPError as exc:
        return False, str(exc)


def notify_siem(db: Session, event: Event) -> None:
    endpoints = db.query(WebhookEndpoint).filter(WebhookEndpoint.active.is_(True)).all()
    payload = {
        "schema": "safe-phishing-simulator.event.v1",
        "event_id": event.id,
        "campaign_id": event.campaign_id,
        "target_id": event.target_id,
        "event_type": event.event_type,
        "created_at": event.created_at.isoformat(),
        "element_id": event.element_id,
        "metadata": event.event_metadata
    }
    for endpoint in endpoints:
        if endpoint.event_filter and event.event_type not in endpoint.event_filter:
            continue
        deliver_webhook(endpoint, payload)
