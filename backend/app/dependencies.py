from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AdminUser, Role
from app.security import decode_admin_access_token


bearer = HTTPBearer(auto_error=False)


def token_from_request(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer)
) -> str | None:
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    settings = get_settings()
    return request.cookies.get(settings.session_cookie_name)


def get_current_admin(
    token: str | None = Depends(token_from_request),
    db: Session = Depends(get_db)
) -> AdminUser:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_admin_access_token(token)
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session") from None
    if payload.get("typ") != "admin_session":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session type")
    admin = db.get(AdminUser, payload.get("sub"))
    if not admin or admin.disabled:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin user not found or disabled")
    return admin


def require_roles(*roles: Role) -> Callable[[AdminUser], AdminUser]:
    allowed = {role.value for role in roles}

    def dependency(admin: AdminUser = Depends(get_current_admin)) -> AdminUser:
        if admin.must_change_password:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Password change required")
        if admin.role not in allowed and admin.role != Role.ADMIN.value:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return admin

    return dependency
