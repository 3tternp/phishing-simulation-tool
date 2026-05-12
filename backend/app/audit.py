from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AdminUser, AuditLog
from app.security import hash_ip


def write_audit(
    db: Session,
    *,
    request: Request | None,
    actor: AdminUser | None,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    details: dict | None = None
) -> None:
    ip = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent", "")[:255] if request else ""
    log = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else "",
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_hash=hash_ip(ip),
        user_agent=user_agent,
        details=details or {}
    )
    db.add(log)
    db.commit()
