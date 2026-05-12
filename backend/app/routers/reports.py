from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, Campaign, Role
from app.services.reports import build_campaign_csv, build_campaign_pdf


router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/campaigns/{campaign_id}.csv")
def campaign_csv(
    campaign_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))
):
    if not db.get(Campaign, campaign_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    csv_body = build_campaign_csv(db, campaign_id)
    write_audit(db, request=request, actor=admin, action=AuditAction.EXPORT_REPORT.value, resource_type="campaign", resource_id=campaign_id, details={"format": "csv"})
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"content-disposition": f'attachment; filename="{campaign_id}-report.csv"'}
    )


@router.get("/campaigns/{campaign_id}.pdf")
def campaign_pdf(
    campaign_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))
):
    if not db.get(Campaign, campaign_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found")
    pdf_body = build_campaign_pdf(db, campaign_id)
    write_audit(db, request=request, actor=admin, action=AuditAction.EXPORT_REPORT.value, resource_type="campaign", resource_id=campaign_id, details={"format": "pdf"})
    return Response(
        content=pdf_body,
        media_type="application/pdf",
        headers={"content-disposition": f'attachment; filename="{campaign_id}-report.pdf"'}
    )
