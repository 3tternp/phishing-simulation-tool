from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, LandingPage, Role
from app.schemas import LandingPageCreate, LandingPageRead, LandingPageUpdate


router = APIRouter(prefix="/landing-pages", tags=["landing-pages"])


@router.get("", response_model=list[LandingPageRead])
def list_landing_pages(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))):
    return db.query(LandingPage).order_by(LandingPage.created_at.desc()).all()


@router.post("", response_model=LandingPageRead)
def create_landing_page(
    payload: LandingPageCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    page = LandingPage(**payload.model_dump(), created_by_id=admin.id)
    db.add(page)
    db.commit()
    db.refresh(page)
    write_audit(db, request=request, actor=admin, action=AuditAction.CREATE.value, resource_type="landing_page", resource_id=page.id)
    return page


@router.put("/{page_id}", response_model=LandingPageRead)
def update_landing_page(
    page_id: str,
    payload: LandingPageUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    page = db.get(LandingPage, page_id)
    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Landing page not found")
    for key, value in payload.model_dump().items():
        setattr(page, key, value)
    db.commit()
    db.refresh(page)
    write_audit(db, request=request, actor=admin, action=AuditAction.UPDATE.value, resource_type="landing_page", resource_id=page.id)
    return page
