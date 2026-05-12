from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def uuid_str() -> str:
    return str(uuid4())


class Role(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    ANALYST = "analyst"
    AUDITOR = "auditor"


class AuthProvider(str, Enum):
    LOCAL = "local"
    ENTRA = "entra"
    GOOGLE = "google"


class CampaignStatus(str, Enum):
    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class LandingPageType(str, Enum):
    TRAINING = "training"
    SIMULATED_LOGIN = "simulated_login"


class EventType(str, Enum):
    EMAIL_QUEUED = "email_queued"
    EMAIL_SENT = "email_sent"
    EMAIL_OPENED = "email_opened"
    EMAIL_CLICKED = "email_clicked"
    PAGE_VISITED = "page_visited"
    BUTTON_CLICKED = "button_clicked"
    SIMULATED_FORM_SUBMITTED = "simulated_form_submitted"
    REPORTED = "reported"
    TRAINING_COMPLETED = "training_completed"


class AuditAction(str, Enum):
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    APPROVAL_SUBMITTED = "approval.submitted"
    APPROVAL_GRANTED = "approval.granted"
    SEND_REQUESTED = "send.requested"
    IMPORT_TARGETS = "targets.imported"
    EXPORT_REPORT = "report.exported"
    WEBHOOK_TEST = "webhook.test"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class AdminUser(Base, TimestampMixin):
    __tablename__ = "admin_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default=Role.ANALYST.value, nullable=False)
    auth_provider: Mapped[str] = mapped_column(String(32), default=AuthProvider.LOCAL.value, nullable=False)
    oidc_subject: Mapped[str | None] = mapped_column(String(255), index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    mfa_secret: Mapped[str | None] = mapped_column(String(64))
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Campaign(Base, TimestampMixin):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default=CampaignStatus.DRAFT.value, index=True, nullable=False)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    email_template_id: Mapped[str | None] = mapped_column(ForeignKey("email_templates.id"), nullable=True)
    landing_page_id: Mapped[str | None] = mapped_column(ForeignKey("landing_pages.id"), nullable=True)
    approved_by_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_days: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    owner: Mapped[AdminUser | None] = relationship("AdminUser", foreign_keys=[owner_id])
    email_template: Mapped["EmailTemplate | None"] = relationship("EmailTemplate")
    landing_page: Mapped["LandingPage | None"] = relationship("LandingPage")


class EmailTemplate(Base, TimestampMixin):
    __tablename__ = "email_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    sender_name: Mapped[str] = mapped_column(String(180), nullable=False)
    sender_email: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    body_html: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)


class LandingPage(Base, TimestampMixin):
    __tablename__ = "landing_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    page_type: Mapped[str] = mapped_column(String(40), default=LandingPageType.TRAINING.value, nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    button_label: Mapped[str] = mapped_column(String(120), default="Continue", nullable=False)
    training_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)


class Target(Base, TimestampMixin):
    __tablename__ = "targets"
    __table_args__ = (UniqueConstraint("campaign_id", "email", name="uq_target_campaign_email"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)
    department: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    delivery_token: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    token_hint: Mapped[str] = mapped_column(String(12), nullable=False)
    authorized_scope: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    campaign: Mapped[Campaign] = relationship("Campaign")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_campaign_type_created", "campaign_id", "event_type", "created_at"),
        Index("ix_events_target_created", "target_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True, nullable=False)
    target_id: Mapped[str | None] = mapped_column(ForeignKey("targets.id", ondelete="SET NULL"), index=True)
    event_type: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    ip_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    element_id: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict, nullable=False)

    campaign: Mapped[Campaign] = relationship("Campaign")
    target: Mapped[Target | None] = relationship("Target")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_actor_created", "actor_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id", ondelete="SET NULL"), index=True)
    actor_email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    resource_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    ip_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class WebhookEndpoint(Base, TimestampMixin):
    __tablename__ = "webhook_endpoints"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    secret: Mapped[str] = mapped_column(String(128), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    event_filter: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
