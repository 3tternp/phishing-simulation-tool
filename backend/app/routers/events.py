from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import require_roles
from app.models import AdminUser, Event, EventType, Role, Target
from app.rate_limit import check_rate_limit
from app.schemas import EventRead, TargetEventCreate
from app.security import hash_ip, hash_token
from app.services.safety import SAFE_EVENT_TYPES
from app.services.webhooks import notify_siem


router = APIRouter(prefix="/events", tags=["events"])

TRANSPARENT_GIF = bytes.fromhex(
    "47494638396101000100800000ffffff00000021f90401000000002c00000000010001000002024401003b"
)


def _target_from_token(db: Session, token: str) -> Target:
    target = db.query(Target).filter(Target.token_hash == hash_token(token)).first()
    if not target or not target.authorized_scope:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation target not found")
    return target


def _record_event(db: Session, request: Request, target: Target, event_type: str, element_id: str = "", metadata: dict | None = None) -> Event:
    if event_type not in SAFE_EVENT_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported safe event type")
    event = Event(
        campaign_id=target.campaign_id,
        target_id=target.id,
        event_type=event_type,
        ip_hash=hash_ip(request.client.host if request.client else None),
        user_agent=request.headers.get("user-agent", "")[:255],
        element_id=element_id,
        event_metadata=metadata or {}
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    notify_siem(db, event)
    return event


@router.post("/target", response_model=EventRead)
def create_target_event(payload: TargetEventCreate, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    check_rate_limit(request, scope="target-events", limit=settings.target_event_rate_limit_per_minute)
    target = _target_from_token(db, payload.token)
    event = _record_event(db, request, target, payload.event_type, payload.element_id, payload.metadata)
    return EventRead(
        id=event.id,
        campaign_id=event.campaign_id,
        target_id=event.target_id,
        event_type=EventType(event.event_type),
        created_at=event.created_at,
        element_id=event.element_id,
        metadata=event.event_metadata
    )


@router.get("/open.gif")
def tracking_pixel(request: Request, t: str = Query(...), db: Session = Depends(get_db)):
    target = _target_from_token(db, t)
    _record_event(db, request, target, EventType.EMAIL_OPENED.value, "tracking-pixel")
    return Response(content=TRANSPARENT_GIF, media_type="image/gif", headers={"cache-control": "no-store, max-age=0"})


@router.get("", response_model=list[EventRead])
def list_events(
    campaign_id: str | None = None,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(require_roles(Role.ANALYST, Role.MANAGER, Role.AUDITOR))
):
    query = db.query(Event)
    if campaign_id:
        query = query.filter(Event.campaign_id == campaign_id)
    events = query.order_by(Event.created_at.desc()).limit(500).all()
    return [
        EventRead(
            id=event.id,
            campaign_id=event.campaign_id,
            target_id=event.target_id,
            event_type=EventType(event.event_type),
            created_at=event.created_at,
            element_id=event.element_id,
            metadata=event.event_metadata
        )
        for event in events
    ]
