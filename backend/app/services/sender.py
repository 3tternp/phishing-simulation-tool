from __future__ import annotations

import json
import smtplib
from email.message import EmailMessage

import httpx
from redis import Redis
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Campaign, EmailTemplate, Event, EventType, Target


QUEUE_NAME = "simulation:email_queue"


def render_template(text: str, *, campaign: Campaign, target: Target, target_url: str, report_url: str, open_pixel_url: str) -> str:
    values = {
        "{{campaign_name}}": campaign.name,
        "{{target_name}}": target.display_name,
        "{{target_email}}": target.email,
        "{{department}}": target.department,
        "{{target_url}}": target_url,
        "{{report_url}}": report_url,
        "{{open_pixel_url}}": open_pixel_url
    }
    rendered = text or ""
    for key, value in values.items():
        rendered = rendered.replace(key, value)
    return rendered


def enqueue_campaign_send(db: Session, campaign: Campaign) -> int:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    targets = db.query(Target).filter(Target.campaign_id == campaign.id, Target.authorized_scope.is_(True)).all()
    for target in targets:
        redis.rpush(QUEUE_NAME, json.dumps({"campaign_id": campaign.id, "target_id": target.id}))
        db.add(Event(campaign_id=campaign.id, target_id=target.id, event_type=EventType.EMAIL_QUEUED.value))
    db.commit()
    return len(targets)


def _message_urls(target: Target) -> tuple[str, str, str]:
    settings = get_settings()
    base_frontend = settings.frontend_app_url.rstrip("/")
    base_api = settings.api_public_url.rstrip("/")
    token = target.delivery_token
    target_url = f"{base_frontend}/target/{target.campaign_id}?t={token}"
    report_url = f"{base_frontend}/target/{target.campaign_id}/report?t={token}"
    open_pixel_url = f"{base_api}/api/v1/events/open.gif?t={token}"
    return target_url, report_url, open_pixel_url


def _send_smtp(template: EmailTemplate, target: Target, subject: str, text_body: str, html_body: str) -> None:
    settings = get_settings()
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = f"{template.sender_name} <{settings.smtp_from_email or template.sender_email}>"
    message["To"] = target.email
    message["X-Simulation-Safety"] = "No credentials collected"
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def _graph_token() -> str:
    settings = get_settings()
    token_url = f"https://login.microsoftonline.com/{settings.graph_tenant_id}/oauth2/v2.0/token"
    response = httpx.post(
        token_url,
        data={
            "client_id": settings.graph_client_id,
            "client_secret": settings.graph_client_secret,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials"
        },
        timeout=20
    )
    response.raise_for_status()
    return response.json()["access_token"]


def _send_graph(template: EmailTemplate, target: Target, subject: str, text_body: str, html_body: str) -> None:
    settings = get_settings()
    access_token = _graph_token()
    sender = settings.graph_sender or template.sender_email
    payload = {
        "message": {
            "subject": subject,
            "body": {
                "contentType": "HTML" if html_body else "Text",
                "content": html_body or text_body
            },
            "toRecipients": [{"emailAddress": {"address": target.email}}],
            "internetMessageHeaders": [{"name": "X-Simulation-Safety", "value": "No credentials collected"}]
        },
        "saveToSentItems": "false"
    }
    response = httpx.post(
        f"https://graph.microsoft.com/v1.0/users/{sender}/sendMail",
        headers={"authorization": f"Bearer {access_token}", "content-type": "application/json"},
        json=payload,
        timeout=20
    )
    response.raise_for_status()


def process_email_job(db: Session, job: dict) -> None:
    settings = get_settings()
    campaign = db.get(Campaign, job["campaign_id"])
    target = db.get(Target, job["target_id"])
    if not campaign or not target or not campaign.email_template_id:
        return
    template = db.get(EmailTemplate, campaign.email_template_id)
    if not template:
        return
    target_url, report_url, open_pixel_url = _message_urls(target)
    subject = render_template(template.subject, campaign=campaign, target=target, target_url=target_url, report_url=report_url, open_pixel_url=open_pixel_url)
    text_body = render_template(template.body_text, campaign=campaign, target=target, target_url=target_url, report_url=report_url, open_pixel_url=open_pixel_url)
    html_body = render_template(template.body_html, campaign=campaign, target=target, target_url=target_url, report_url=report_url, open_pixel_url=open_pixel_url)

    if settings.smtp_enabled:
        _send_smtp(template, target, subject, text_body, html_body)
    elif settings.graph_enabled:
        _send_graph(template, target, subject, text_body, html_body)
    else:
        # Dry-run mode for development. The queue still creates auditable email_sent events.
        pass

    db.add(Event(campaign_id=campaign.id, target_id=target.id, event_type=EventType.EMAIL_SENT.value))
    db.commit()
