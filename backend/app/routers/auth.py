from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from jose import JWTError
from sqlalchemy.orm import Session

from app.audit import write_audit
from app.auth.oidc import complete_oidc_login, start_oidc_login
from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_admin
from app.models import AdminUser, AuditAction, AuthProvider, Role
from app.rate_limit import check_rate_limit
from app.schemas import AdminRead, LocalLoginStart, LocalLoginStartResponse, LocalLoginVerify, PasswordChange, TokenResponse
from app.security import (
    create_admin_access_token,
    create_mfa_challenge,
    create_totp_secret,
    decode_mfa_challenge,
    hash_password,
    totp_provisioning_uri,
    verify_password,
    verify_totp
)


router = APIRouter(prefix="/auth", tags=["auth"])


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        max_age=settings.jwt_exp_minutes * 60
    )


@router.post("/local/start", response_model=LocalLoginStartResponse)
def local_login_start(payload: LocalLoginStart, request: Request, db: Session = Depends(get_db)) -> LocalLoginStartResponse:
    settings = get_settings()
    check_rate_limit(request, scope="auth-local", limit=settings.admin_rate_limit_per_minute)
    admin = db.query(AdminUser).filter(AdminUser.email == payload.email.lower()).first()
    if not admin or admin.auth_provider != AuthProvider.LOCAL.value or admin.disabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid login")
    if not verify_password(payload.password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid login")

    if not admin.mfa_secret:
        admin.mfa_secret = create_totp_secret()
        db.commit()
    challenge = create_mfa_challenge(admin)
    show_setup = (not admin.mfa_enabled) or admin.must_change_password
    return LocalLoginStartResponse(
        challenge_id=challenge,
        mfa_setup_uri=totp_provisioning_uri(admin.mfa_secret, admin.email) if show_setup else None
    )


@router.post("/local/verify", response_model=TokenResponse)
def local_login_verify(
    payload: LocalLoginVerify,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
) -> TokenResponse:
    settings = get_settings()
    check_rate_limit(request, scope="auth-mfa", limit=settings.admin_rate_limit_per_minute)
    try:
        admin_id = decode_mfa_challenge(payload.challenge_id)
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired MFA challenge") from None
    admin = db.get(AdminUser, admin_id)
    if not admin or admin.disabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid login")
    if not verify_totp(admin.mfa_secret, payload.code):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")
    if not admin.mfa_enabled:
        admin.mfa_enabled = True
        db.commit()
    token = create_admin_access_token(admin)
    set_session_cookie(response, token)
    write_audit(db, request=request, actor=admin, action=AuditAction.AUTH_LOGIN.value, details={"provider": "local"})
    return TokenResponse(access_token=token, admin=AdminRead.model_validate(admin))


@router.get("/oidc/{provider}/login")
def oidc_login(provider: str) -> RedirectResponse:
    try:
        return RedirectResponse(start_oidc_login(provider))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/oidc/{provider}/callback")
def oidc_callback(provider: str, state: str, code: str, request: Request, db: Session = Depends(get_db)) -> RedirectResponse:
    try:
        identity = complete_oidc_login(provider, state, code)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    admin = db.query(AdminUser).filter(AdminUser.email == identity["email"]).first()
    if not admin:
        admin = AdminUser(
            email=identity["email"],
            display_name=identity["display_name"],
            role=Role.ANALYST.value,
            auth_provider=provider,
            oidc_subject=identity["subject"]
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
    elif admin.disabled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin user is disabled")
    else:
        admin.display_name = identity["display_name"]
        admin.auth_provider = provider
        admin.oidc_subject = identity["subject"]
        db.commit()

    token = create_admin_access_token(admin)
    response = RedirectResponse(get_settings().frontend_app_url)
    set_session_cookie(response, token)
    write_audit(db, request=request, actor=admin, action=AuditAction.AUTH_LOGIN.value, details={"provider": provider})
    return response


@router.post("/logout")
def logout(request: Request, response: Response, admin: AdminUser = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    response.delete_cookie(settings.session_cookie_name)
    write_audit(db, request=request, actor=admin, action=AuditAction.AUTH_LOGOUT.value)
    return {"ok": True}


@router.post("/change-password", response_model=AdminRead)
def change_password(
    payload: PasswordChange,
    request: Request,
    admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
) -> AdminRead:
    if admin.auth_provider != AuthProvider.LOCAL.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password changes are only supported for local accounts")
    if not verify_password(payload.current_password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
    admin.password_hash = hash_password(payload.new_password)
    admin.must_change_password = False
    db.commit()
    db.refresh(admin)
    write_audit(db, request=request, actor=admin, action=AuditAction.UPDATE.value, resource_type="admin_user", resource_id=admin.id, details={"changed": "password"})
    return AdminRead.model_validate(admin)


@router.get("/me", response_model=AdminRead)
def me(admin: AdminUser = Depends(get_current_admin)) -> AdminRead:
    return AdminRead.model_validate(admin)


@router.get("/providers")
def providers() -> dict:
    settings = get_settings()
    return {
        "local": True,
        "entra": settings.entra_enabled and bool(settings.entra_client_id),
        "google": settings.google_enabled and bool(settings.google_client_id)
    }


def ensure_bootstrap_admin(db: Session) -> None:
    settings = get_settings()
    existing = db.query(AdminUser).filter(AdminUser.email == settings.bootstrap_admin_email.lower()).first()
    if existing:
        return
    admin = AdminUser(
        email=settings.bootstrap_admin_email.lower(),
        display_name="Bootstrap Admin",
        role=Role.ADMIN.value,
        auth_provider=AuthProvider.LOCAL.value,
        password_hash=hash_password(settings.bootstrap_admin_password),
        mfa_secret=create_totp_secret(),
        mfa_enabled=False,
        must_change_password=True
    )
    db.add(admin)
    db.commit()
