from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException, status


SENSITIVE_METADATA_KEYS = {
    "password",
    "passwd",
    "passcode",
    "credential",
    "credentials",
    "mfa",
    "otp",
    "totp",
    "code",
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "session",
    "sessionid",
    "cookie",
    "authorization",
    "secret",
    "private_key",
    "ssn",
    "credit_card"
}

UNSAFE_TEMPLATE_PATTERNS = [
    re.compile(r"\benter\s+(your\s+)?password\b", re.I),
    re.compile(r"\bsubmit\s+(your\s+)?password\b", re.I),
    re.compile(r"\bprovide\s+(your\s+)?(mfa|otp|verification code|passcode)\b", re.I),
    re.compile(r"\bconfirm\s+(your\s+)?(bank|credit card|wire|payment)\b", re.I),
    re.compile(r"\bseed phrase\b|\bprivate key\b", re.I),
    re.compile(r"\bsend\s+(us\s+)?(credentials|password|token|cookie)\b", re.I)
]

SAFE_EVENT_TYPES = {
    "email_opened",
    "email_clicked",
    "page_visited",
    "button_clicked",
    "simulated_form_submitted",
    "reported",
    "training_completed"
}


def _fail(message: str) -> None:
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


def assert_safe_email_template(subject: str, body_text: str, body_html: str = "") -> None:
    content = "\n".join([subject or "", body_text or "", body_html or ""])
    for pattern in UNSAFE_TEMPLATE_PATTERNS:
        if pattern.search(content):
            _fail(
                "Email templates must not request passwords, MFA codes, OAuth tokens, payment data, "
                "banking details, or other secrets."
            )


def assert_safe_landing_page(page_type: str, title: str, body: str, training_markdown: str = "") -> None:
    content = "\n".join([title or "", body or "", training_markdown or ""])
    for pattern in UNSAFE_TEMPLATE_PATTERNS:
        if pattern.search(content):
            _fail(
                "Landing pages may simulate interaction, but text must not instruct targets to submit real secrets."
            )


def _walk_metadata(value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in SENSITIVE_METADATA_KEYS or any(item in normalized for item in SENSITIVE_METADATA_KEYS):
                _fail(f"Sensitive metadata field is not allowed: {path}{key}")
            _walk_metadata(nested, f"{path}{key}.")
    elif isinstance(value, list):
        if len(value) > 50:
            _fail("Metadata arrays are too large.")
        for index, nested in enumerate(value):
            _walk_metadata(nested, f"{path}{index}.")
    elif isinstance(value, str):
        if len(value) > 500:
            _fail("Metadata string values must be 500 characters or less.")
        if re.search(r"bearer\s+[a-z0-9._~-]+", value, re.I):
            _fail("Metadata must not contain bearer tokens.")
    elif value is not None and not isinstance(value, (bool, int, float)):
        _fail("Metadata values must be JSON scalars, arrays, or objects.")


def assert_no_sensitive_metadata(metadata: dict[str, Any]) -> None:
    if len(metadata) > 25:
        _fail("Metadata contains too many fields.")
    _walk_metadata(metadata)


def sanitize_target_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    assert_no_sensitive_metadata(metadata)
    return metadata
