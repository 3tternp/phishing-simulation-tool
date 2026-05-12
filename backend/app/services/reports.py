from __future__ import annotations

import csv
from io import BytesIO, StringIO

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Campaign, Event, Target


def campaign_metrics(db: Session, campaign_id: str) -> dict:
    target_count = db.query(func.count(Target.id)).filter(Target.campaign_id == campaign_id).scalar() or 0
    event_rows = (
        db.query(Event.event_type, func.count(Event.id), func.count(func.distinct(Event.target_id)))
        .filter(Event.campaign_id == campaign_id)
        .group_by(Event.event_type)
        .all()
    )
    counts = {row[0]: int(row[1]) for row in event_rows}
    unique_targets = {row[0]: int(row[2]) for row in event_rows}
    denominator = target_count or 1
    rates = {
        key: round((unique_targets.get(key, 0) / denominator) * 100, 2)
        for key in ["email_opened", "email_clicked", "reported", "training_completed", "simulated_form_submitted"]
    }
    return {
        "campaign_id": campaign_id,
        "targets": target_count,
        "counts": counts,
        "unique_targets": unique_targets,
        "rates": rates
    }


def build_campaign_csv(db: Session, campaign_id: str) -> str:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["target_email", "target_name", "department", "event_type", "event_time", "element_id"])
    rows = (
        db.query(Target, Event)
        .outerjoin(Event, Target.id == Event.target_id)
        .filter(Target.campaign_id == campaign_id)
        .order_by(Target.email.asc(), Event.created_at.asc())
        .all()
    )
    for target, event in rows:
        writer.writerow([
            target.email,
            target.display_name,
            target.department,
            event.event_type if event else "",
            event.created_at.isoformat() if event else "",
            event.element_id if event else ""
        ])
    return output.getvalue()


def build_campaign_pdf(db: Session, campaign_id: str) -> bytes:
    campaign = db.get(Campaign, campaign_id)
    metrics = campaign_metrics(db, campaign_id)
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER, title="Phishing Simulation Report")
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Phishing Simulation Report", styles["Title"]),
        Paragraph(campaign.name if campaign else campaign_id, styles["Heading2"]),
        Paragraph("This report contains safe awareness metrics only. No target credentials are collected or stored.", styles["BodyText"]),
        Spacer(1, 16)
    ]
    table_data = [["Metric", "Value"]]
    table_data.append(["Targets", str(metrics["targets"])])
    for key, value in metrics["rates"].items():
        table_data.append([key.replace("_", " ").title(), f"{value}%"])
    for key, value in metrics["counts"].items():
        table_data.append([f"{key.replace('_', ' ').title()} events", str(value)])

    table = Table(table_data, colWidths=[260, 180])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0e6b68")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d7e3e6")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))
    story.append(table)
    doc.build(story)
    return buffer.getvalue()
