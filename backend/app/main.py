from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.bootstrap import migrate_schema, seed_default_content
from app.database import Base, SessionLocal, engine
from app.routers import admin, auth, campaigns, events, landing_pages, reports, target_experience, targets, templates, webhooks
from app.routers.auth import ensure_bootstrap_admin


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Safe phishing simulation platform for authorized internal security awareness. "
        "Target-facing APIs reject passwords, MFA codes, OAuth tokens, session cookies, and credentials."
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        migrate_schema(db)
        ensure_bootstrap_admin(db)
        seed_default_content(db)
    finally:
        db.close()


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(campaigns.router, prefix="/api/v1")
app.include_router(templates.router, prefix="/api/v1")
app.include_router(landing_pages.router, prefix="/api/v1")
app.include_router(targets.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")
app.include_router(target_experience.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.include_router(webhooks.router, prefix="/api/v1")
app.include_router(admin.router, prefix="/api/v1")
