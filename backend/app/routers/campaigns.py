from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, Campaign, CampaignStatus, Role
from app.schemas import CampaignApproval, CampaignCreate, CampaignRead, CampaignUpdate, MetricsRead
from app.services.reports import campaign_metrics
from app.services.sender import enqueue_campaign_send


router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.get("", response_model=list[CampaignRead])
def list_campaigns(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))):
    return db.query(Campaign).order_by(Campaign.created_at.desc()).all()


@router.post("", response_model=CampaignRead)
def create_campaign(
    payload: CampaignCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    campaign = Campaign(**payload.model_dump(), owner_id=admin.id, status=CampaignStatus.DRAFT.value)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    write_audit(db, request=request, actor=admin, action=AuditAction.CREATE.value, resource_type="campaign", resource_id=campaign.id)
    return campaign


@router.patch("/{campaign_id}", response_model=CampaignRead)
def update_campaign(
    campaign_id: str,
    payload: CampaignUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    if campaign.status not in {CampaignStatus.DRAFT.value, CampaignStatus.PAUSED.value}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only draft or paused campaigns can be edited")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(campaign, key, value)
    db.commit()
    db.refresh(campaign)
    write_audit(db, request=request, actor=admin, action=AuditAction.UPDATE.value, resource_type="campaign", resource_id=campaign.id)
    return campaign


@router.post("/{campaign_id}/submit-approval", response_model=CampaignRead)
def submit_approval(
    campaign_id: str,
    payload: CampaignApproval,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    if not campaign.email_template_id or not campaign.landing_page_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Campaign requires an email template and landing page")
    campaign.status = CampaignStatus.PENDING_APPROVAL.value
    db.commit()
    db.refresh(campaign)
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.APPROVAL_SUBMITTED.value,
        resource_type="campaign",
        resource_id=campaign.id,
        details={"note": payload.note}
    )
    return campaign


@router.post("/{campaign_id}/approve", response_model=CampaignRead)
def approve_campaign(
    campaign_id: str,
    payload: CampaignApproval,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.ADMIN, Role.MANAGER))
):
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    if campaign.status != CampaignStatus.PENDING_APPROVAL.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Campaign must be pending approval")
    campaign.status = CampaignStatus.APPROVED.value
    campaign.approved_by_id = admin.id
    campaign.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(campaign)
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.APPROVAL_GRANTED.value,
        resource_type="campaign",
        resource_id=campaign.id,
        details={"note": payload.note}
    )
    return campaign


@router.post("/{campaign_id}/send")
def send_campaign(
    campaign_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
) -> dict:
    campaign = db.get(Campaign, campaign_id)
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    if campaign.status != CampaignStatus.APPROVED.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Campaign must be approved before sending")
    queued = enqueue_campaign_send(db, campaign)
    campaign.status = CampaignStatus.RUNNING.value
    db.commit()
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.SEND_REQUESTED.value,
        resource_type="campaign",
        resource_id=campaign.id,
        details={"queued": queued}
    )
    return {"queued": queued}


@router.get("/{campaign_id}/metrics", response_model=MetricsRead)
def metrics(campaign_id: str, db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))):
    if not db.get(Campaign, campaign_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    return campaign_metrics(db, campaign_id)
