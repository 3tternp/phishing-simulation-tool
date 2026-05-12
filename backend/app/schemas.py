from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

import re

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.models import CampaignStatus, EventType, LandingPageType, Role
from app.services.safety import assert_no_sensitive_metadata, assert_safe_email_template, assert_safe_landing_page


EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def validate_email_like(value: str) -> str:
    normalized = str(value or "").strip().lower()
    if not EMAIL_RE.match(normalized):
        raise ValueError("Enter a valid email address")
    return normalized


class AdminRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    role: Role
    auth_provider: str
    mfa_enabled: bool
    must_change_password: bool


class AdminRoleUpdate(BaseModel):
    role: Role
    disabled: bool | None = None


class LocalLoginStart(BaseModel):
    email: str
    password: str = Field(min_length=12, max_length=72)

    @field_validator("email")
    @classmethod
    def email_is_valid(cls, value: str) -> str:
        return validate_email_like(value)


class LocalLoginStartResponse(BaseModel):
    challenge_id: str
    mfa_required: bool = True
    mfa_setup_uri: str | None = None


class LocalLoginVerify(BaseModel):
    challenge_id: str
    code: str = Field(min_length=6, max_length=8)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=12, max_length=72)
    new_password: str = Field(min_length=12, max_length=72)

    @model_validator(mode="after")
    def password_is_changed(self) -> "PasswordChange":
        if self.current_password == self.new_password:
            raise ValueError("New password must be different from the current password")
        return self


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    admin: AdminRead


class CampaignCreate(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=4000)
    email_template_id: str | None = None
    landing_page_id: str | None = None
    retention_days: int = Field(default=180, ge=7, le=730)
    settings: dict[str, Any] = Field(default_factory=dict)


class CampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    email_template_id: str | None = None
    landing_page_id: str | None = None
    retention_days: int | None = Field(default=None, ge=7, le=730)
    settings: dict[str, Any] | None = None


class CampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    status: CampaignStatus
    email_template_id: str | None
    landing_page_id: str | None
    retention_days: int
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None


class CampaignApproval(BaseModel):
    note: str = Field(min_length=8, max_length=2000)


class EmailTemplateCreate(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    sender_name: str = Field(min_length=2, max_length=180)
    sender_email: str
    subject: str = Field(min_length=3, max_length=255)
    body_text: str = Field(min_length=20, max_length=20000)
    body_html: str = Field(default="", max_length=40000)

    @model_validator(mode="after")
    def safe_template(self) -> "EmailTemplateCreate":
        self.sender_email = validate_email_like(self.sender_email)
        assert_safe_email_template(self.subject, self.body_text, self.body_html)
        return self


class EmailTemplateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    sender_name: str
    sender_email: str
    subject: str
    body_text: str
    body_html: str
    created_at: datetime


class EmailTemplateUpdate(EmailTemplateCreate):
    pass


class LandingPageCreate(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    page_type: LandingPageType = LandingPageType.TRAINING
    title: str = Field(min_length=3, max_length=220)
    body: str = Field(min_length=20, max_length=20000)
    button_label: str = Field(default="Continue", min_length=2, max_length=120)
    training_markdown: str = Field(default="", max_length=20000)

    @model_validator(mode="after")
    def safe_landing(self) -> "LandingPageCreate":
        assert_safe_landing_page(self.page_type.value, self.title, self.body, self.training_markdown)
        return self


class LandingPageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    page_type: LandingPageType
    title: str
    body: str
    button_label: str
    training_markdown: str
    created_at: datetime


class LandingPageUpdate(LandingPageCreate):
    pass


class TargetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    email: str
    display_name: str
    department: str
    token_hint: str
    authorized_scope: bool
    created_at: datetime


class TargetManualCreate(BaseModel):
    email: str
    display_name: str = Field(min_length=1, max_length=180)
    department: str = Field(default="", max_length=160)
    authorized_scope: bool

    @field_validator("email")
    @classmethod
    def email_is_valid(cls, value: str) -> str:
        return validate_email_like(value)


class TargetStatusRead(BaseModel):
    target_id: str
    email: str
    display_name: str
    department: str
    email_sent: bool
    link_clicked: bool
    reported: bool
    awareness_completed: bool
    simulated_form_submitted: bool
    last_event_at: datetime | None
    last_event_type: str | None


class TargetImportResponse(BaseModel):
    created: int
    skipped_duplicates: int
    errors: list[str]


class TargetEventCreate(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    event_type: Literal[
        "email_opened",
        "email_clicked",
        "page_visited",
        "button_clicked",
        "simulated_form_submitted",
        "reported",
        "training_completed"
    ]
    element_id: str = Field(default="", max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def safe_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        assert_no_sensitive_metadata(value)
        return value


class EventRead(BaseModel):
    id: str
    campaign_id: str
    target_id: str | None
    event_type: EventType
    created_at: datetime
    element_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class MetricsRead(BaseModel):
    campaign_id: str
    targets: int
    counts: dict[str, int]
    unique_targets: dict[str, int]
    rates: dict[str, float]


class WebhookCreate(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    url: HttpUrl
    secret: str = Field(min_length=24, max_length=128)
    event_filter: list[str] = Field(default_factory=list)
    active: bool = True


class WebhookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    url: str
    active: bool
    event_filter: list[str]
    created_at: datetime


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    actor_email: str
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, Any]
