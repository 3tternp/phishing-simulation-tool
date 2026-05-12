from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.audit import write_audit
from app.models import AdminUser, AuditAction, AuditLog, Role
from app.schemas import AdminRead, AdminRoleUpdate, AuditRead
from app.services.retention import purge_expired_campaign_data


router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[AdminRead])
def admin_users(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ADMIN))):
    return db.query(AdminUser).order_by(AdminUser.created_at.desc()).all()


@router.patch("/users/{admin_id}", response_model=AdminRead)
def update_admin_user(
    admin_id: str,
    payload: AdminRoleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.ADMIN))
):
    subject = db.get(AdminUser, admin_id)
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Admin user not found")
    subject.role = payload.role.value
    if payload.disabled is not None:
        subject.disabled = payload.disabled
    db.commit()
    db.refresh(subject)
    write_audit(
        db,
        request=request,
        actor=admin,
        action=AuditAction.UPDATE.value,
        resource_type="admin_user",
        resource_id=subject.id,
        details={"role": subject.role, "disabled": subject.disabled}
    )
    return subject


@router.get("/audit-logs", response_model=list[AuditRead])
def audit_logs(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.AUDITOR, Role.ADMIN))):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(1000).all()


@router.post("/retention/purge-expired")
def purge_expired(request: Request, db: Session = Depends(get_db), admin: AdminUser = Depends(require_roles(Role.ADMIN))):
    result = purge_expired_campaign_data(db)
    write_audit(db, request=request, actor=admin, action=AuditAction.DELETE.value, resource_type="retention", details=result)
    return result
