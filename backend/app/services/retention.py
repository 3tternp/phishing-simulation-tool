from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Campaign, Event, Target


def purge_expired_campaign_data(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    purged_events = 0
    purged_targets = 0
    campaigns = db.query(Campaign).all()
    for campaign in campaigns:
        cutoff = now - timedelta(days=campaign.retention_days)
        if campaign.created_at > cutoff:
            continue
        purged_events += db.query(Event).filter(Event.campaign_id == campaign.id).delete(synchronize_session=False)
        purged_targets += db.query(Target).filter(Target.campaign_id == campaign.id).delete(synchronize_session=False)
        campaign.status = "archived"
    db.commit()
    return {"purged_events": purged_events, "purged_targets": purged_targets}
