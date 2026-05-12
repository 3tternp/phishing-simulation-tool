from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, AuditAction, Role, WebhookEndpoint
from app.schemas import WebhookCreate, WebhookRead
from app.services.webhooks import deliver_webhook


router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("", response_model=list[WebhookRead])
def list_webhooks(db: Session = Depends(get_db), _: AdminUser = Depends(require_roles(Role.MANAGER, Role.AUDITOR))):
    return db.query(WebhookEndpoint).order_by(WebhookEndpoint.created_at.desc()).all()


@router.post("", response_model=WebhookRead)
def create_webhook(
    payload: WebhookCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    endpoint = WebhookEndpoint(**payload.model_dump(mode="json"), created_by_id=admin.id)
    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)
    write_audit(db, request=request, actor=admin, action=AuditAction.CREATE.value, resource_type="webhook", resource_id=endpoint.id)
    return endpoint


@router.post("/{webhook_id}/test")
def test_webhook(
    webhook_id: str,
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_roles(Role.MANAGER))
):
    endpoint = db.get(WebhookEndpoint, webhook_id)
    if not endpoint:
        return {"ok": False, "message": "Webhook not found"}
    ok, message = deliver_webhook(endpoint, {"schema": "safe-phishing-simulator.test.v1", "webhook_id": endpoint.id})
    write_audit(db, request=request, actor=admin, action=AuditAction.WEBHOOK_TEST.value, resource_type="webhook", resource_id=endpoint.id, details={"ok": ok, "message": message})
    return {"ok": ok, "message": message}
