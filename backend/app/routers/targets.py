import csv
from io import StringIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.config import get_settings
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, Campaign, Target, Role
from app.models import Event
from app.schemas import TargetImportResponse, TargetManualCreate, TargetRead, TargetStatusRead
from app.security import hash_token, new_target_token
from app.services.imports import parse_target_import


router = APIRouter(prefix="/targets", tags=["targets"])


@router.get("/{campaign_id}", response_model=list[TargetRead])
def list_targets(campaign_id: str, db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))):
    return db.query(Target).filter(Target.campaign_id == campaign_id).order_by(Target.created_at.desc()).all()


@router.post("/{campaign_id}/manual", response_model=TargetRead)
def add_manual_target(
    campaign_id: str,
    payload: TargetManualCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    if not payload.authorized_scope:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Target must be confirmed as authorized scope")
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    existing = db.query(Target).filter(Target.campaign_id == campaign_id, Target.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Target already exists in this campaign")
    token = new_target_token()
    target = Target(
        campaign_id=campaign_id,
        email=payload.email,
        display_name=payload.display_name,
        department=payload.department,
        delivery_token=token,
        token_hash=hash_token(token),
        token_hint=token[-10:],
        authorized_scope=True
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.CREATE.value,
        resource_type="target",
        resource_id=target.id,
        details={"campaign_id": campaign_id, "email": target.email}
    )
    return target


@router.get("/{campaign_id}/statuses", response_model=list[TargetStatusRead])
def target_statuses(
    campaign_id: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))
):
    targets = db.query(Target).filter(Target.campaign_id == campaign_id).order_by(Target.email.asc()).all()
    events = db.query(Event).filter(Event.campaign_id == campaign_id).order_by(Event.created_at.asc()).all()
    by_target: dict[str, list[Event]] = {}
    for event in events:
        if event.target_id:
            by_target.setdefault(event.target_id, []).append(event)

    rows: list[TargetStatusRead] = []
    for target in targets:
        target_events = by_target.get(target.id, [])
        event_types = {event.event_type for event in target_events}
        last_event = target_events[-1] if target_events else None
        rows.append(TargetStatusRead(
            target_id=target.id,
            email=target.email,
            display_name=target.display_name,
            department=target.department,
            email_sent="email_sent" in event_types,
            link_clicked="email_clicked" in event_types or "page_visited" in event_types,
            reported="reported" in event_types,
            awareness_completed="training_completed" in event_types,
            simulated_form_submitted="simulated_form_submitted" in event_types,
            last_event_at=last_event.created_at if last_event else None,
            last_event_type=last_event.event_type if last_event else None
        ))
    return rows


@router.post("/{campaign_id}/import", response_model=TargetImportResponse)
async def import_targets(
    campaign_id: str,
    request: Request,
    authorized_scope: bool = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    if not authorized_scope:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Targets must be confirmed as authorized scope")
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")

    content = await file.read()
    parsed, errors = parse_target_import(file.filename or "targets.csv", content)
    created = 0
    skipped = 0
    for item in parsed[:5000]:
        existing = db.query(Target).filter(Target.campaign_id == campaign_id, Target.email == item["email"]).first()
        if existing:
            skipped += 1
            continue
        token = new_target_token()
        target = Target(
            campaign_id=campaign_id,
            email=item["email"],
            display_name=item["display_name"],
            department=item["department"],
            delivery_token=token,
            token_hash=hash_token(token),
            token_hint=token[-10:],
            authorized_scope=True
        )
        db.add(target)
        try:
            db.flush()
            created += 1
        except IntegrityError:
            db.rollback()
            skipped += 1
    db.commit()
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.IMPORT_TARGETS.value,
        resource_type="campaign",
        resource_id=campaign_id,
        details={"created": created, "skipped_duplicates": skipped, "errors": errors[:10]}
    )
    return TargetImportResponse(created=created, skipped_duplicates=skipped, errors=errors[:50])


@router.get("/{campaign_id}/delivery-links.csv")
def delivery_links_csv(
    campaign_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER, Role.AUDITOR))
):
    if not db.get(Campaign, campaign_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    settings = get_settings()
    frontend = settings.frontend_app_url.rstrip("/")
    api = settings.api_public_url.rstrip("/")
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["email", "display_name", "department", "target_url", "report_url", "open_pixel_url"])
    targets = db.query(Target).filter(Target.campaign_id == campaign_id).order_by(Target.email.asc()).all()
    for target in targets:
        token = target.delivery_token
        writer.writerow([
            target.email,
            target.display_name,
            target.department,
            f"{frontend}/target/{campaign_id}?t={token}",
            f"{frontend}/target/{campaign_id}/report?t={token}",
            f"{api}/api/v1/events/open.gif?t={token}"
        ])
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.EXPORT_REPORT.value,
        resource_type="campaign",
        resource_id=campaign_id,
        details={"format": "delivery-links-csv"}
    )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"content-disposition": f'attachment; filename="{campaign_id}-delivery-links.csv"'}
    )
