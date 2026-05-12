from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import EmailTemplate, LandingPage, LandingPageType


DEFAULT_EMAIL_TEMPLATES = [
    {
        "name": "Gmail-style storage awareness",
        "sender_name": "Workspace Awareness",
        "sender_email": "workspace-awareness@example.test",
        "subject": "Gmail storage review notice",
        "body_text": (
            "Hello {{target_name}},\n\n"
            "This authorized simulation imitates a common cloud-mail storage notice.\n\n"
            "Review the awareness page: {{target_url}}\n"
            "Report this message safely: {{report_url}}\n\n"
            "Security Awareness Team"
        ),
        "body_html": (
            "<p>Hello {{target_name}},</p>"
            "<p>This authorized simulation imitates a common cloud-mail storage notice.</p>"
            "<p><a href=\"{{target_url}}\">Review the awareness page</a></p>"
            "<p><a href=\"{{report_url}}\">Report this message safely</a></p>"
            "<img alt=\"\" width=\"1\" height=\"1\" src=\"{{open_pixel_url}}\">"
        )
    },
    {
        "name": "Facebook-style page activity awareness",
        "sender_name": "Social Media Awareness",
        "sender_email": "social-awareness@example.test",
        "subject": "Facebook page activity review",
        "body_text": (
            "Hello {{target_name}},\n\n"
            "This authorized simulation imitates a social-media page activity alert.\n\n"
            "Open the safe awareness page: {{target_url}}\n"
            "Report this message safely: {{report_url}}\n\n"
            "Security Awareness Team"
        ),
        "body_html": (
            "<p>Hello {{target_name}},</p>"
            "<p>This authorized simulation imitates a social-media page activity alert.</p>"
            "<p><a href=\"{{target_url}}\">Open the safe awareness page</a></p>"
            "<p><a href=\"{{report_url}}\">Report this message safely</a></p>"
            "<img alt=\"\" width=\"1\" height=\"1\" src=\"{{open_pixel_url}}\">"
        )
    },
    {
        "name": "Outlook-style mailbox awareness",
        "sender_name": "Microsoft 365 Awareness",
        "sender_email": "m365-awareness@example.test",
        "subject": "Outlook mailbox security review",
        "body_text": (
            "Hello {{target_name}},\n\n"
            "This authorized simulation imitates a mailbox security notice.\n\n"
            "Open the training page: {{target_url}}\n"
            "Report this message safely: {{report_url}}\n\n"
            "Security Awareness Team"
        ),
        "body_html": (
            "<p>Hello {{target_name}},</p>"
            "<p>This authorized simulation imitates a mailbox security notice.</p>"
            "<p><a href=\"{{target_url}}\">Open the training page</a></p>"
            "<p><a href=\"{{report_url}}\">Report this message safely</a></p>"
            "<img alt=\"\" width=\"1\" height=\"1\" src=\"{{open_pixel_url}}\">"
        )
    }
]


DEFAULT_LANDING_PAGES = [
    {
        "name": "Welcome prank awareness reveal",
        "page_type": LandingPageType.TRAINING.value,
        "title": "Welcome. This was a phishing awareness simulation.",
        "body": (
            "You reached a safe training page, not a real login or service portal. "
            "This is a sanctioned awareness exercise. No credentials, MFA codes, tokens, or cookies were requested or collected."
        ),
        "button_label": "Complete awareness review",
        "training_markdown": (
            "Pause before clicking unexpected links. Check the sender, inspect the destination, avoid submitting secrets, "
            "and report suspicious messages through the approved channel."
        )
    },
    {
        "name": "Safe simulated login reveal",
        "page_type": LandingPageType.SIMULATED_LOGIN.value,
        "title": "Security awareness checkpoint",
        "body": (
            "This page safely imitates a login interaction for training. Password-like fields are cleared in your browser "
            "before a safe interaction event is recorded."
        ),
        "button_label": "Continue",
        "training_markdown": (
            "A real phishing page tries to capture secrets. This simulator records only safe events such as page visited, "
            "button clicked, and simulated form submitted."
        )
    }
]


def migrate_schema(db: Session) -> None:
    db.execute(text("ALTER TABLE admin_users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT TRUE"))
    db.commit()


def seed_default_content(db: Session) -> None:
    existing_template_names = {item[0] for item in db.query(EmailTemplate.name).all()}
    for item in DEFAULT_EMAIL_TEMPLATES:
        if item["name"] not in existing_template_names:
            db.add(EmailTemplate(**item))

    existing_page_names = {item[0] for item in db.query(LandingPage.name).all()}
    for item in DEFAULT_LANDING_PAGES:
        if item["name"] not in existing_page_names:
            db.add(LandingPage(**item))
    db.commit()
