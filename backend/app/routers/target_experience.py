from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Campaign, LandingPage, Target
from app.security import hash_token


router = APIRouter(prefix="/target", tags=["target-experience"])


@router.get("/context")
def target_context(t: str = Query(...), db: Session = Depends(get_db)) -> dict:
    target = db.query(Target).filter(Target.token_hash == hash_token(t), Target.authorized_scope.is_(True)).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation target not found")
    campaign = db.get(Campaign, target.campaign_id)
    if not campaign or not campaign.landing_page_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation landing page not found")
    page = db.get(LandingPage, campaign.landing_page_id)
    if not page:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation landing page not found")
    return {
        "campaign_id": campaign.id,
        "campaign_name": campaign.name,
        "target_display_name": target.display_name,
        "landing_page": {
            "id": page.id,
            "page_type": page.page_type,
            "title": page.title,
            "body": page.body,
            "button_label": page.button_label,
            "training_markdown": page.training_markdown
        }
    }
