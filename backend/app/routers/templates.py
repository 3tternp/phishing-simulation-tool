from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, EmailTemplate, Role
from app.schemas import EmailTemplateCreate, EmailTemplateRead, EmailTemplateUpdate


router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("/email", response_model=list[EmailTemplateRead])
def list_email_templates(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))):
    return db.query(EmailTemplate).order_by(EmailTemplate.created_at.desc()).all()


@router.post("/email", response_model=EmailTemplateRead)
def create_email_template(
    payload: EmailTemplateCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    template = EmailTemplate(**payload.model_dump(), created_by_id=admin.id)
    db.add(template)
    db.commit()
    db.refresh(template)
    write_audit(db, request=request, actor=admin, action=AuditAction.CREATE.value, resource_type="email_template", resource_id=template.id)
    return template


@router.put("/email/{template_id}", response_model=EmailTemplateRead)
def update_email_template(
    template_id: str,
    payload: EmailTemplateUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    template = db.get(EmailTemplate, template_id)
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email template not found")
    for key, value in payload.model_dump().items():
        setattr(template, key, value)
    db.commit()
    db.refresh(template)
    write_audit(db, request=request, actor=admin, action=AuditAction.UPDATE.value, resource_type="email_template", resource_id=template.id)
    return template
