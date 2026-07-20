"""FastAPI dependencies."""
from datetime import timedelta
from secrets import compare_digest

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import auth
from app.db import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

CREDS = status.HTTP_401_UNAUTHORIZED


def authenticate_user(db: Session, username: str, password: str) -> str | None:
    """Return username if credentials match admin, else None.

    Admin password is configured via env in plaintext; compared with compare_digest
    to avoid timing leaks. Rotate via env if exposed.
    """
    settings = get_settings()
    if username == settings.admin_username and compare_digest(password, settings.admin_password):
        return username
    return None


def get_current_user(token: str | None = Depends(oauth2_scheme)) -> str:
    """Validate JWT from Authorization header. Returns username."""
    if not token:
        raise HTTPException(status_code=CREDS, detail="Not authenticated")
    payload = auth.decode_access_token(token)
    if payload is None:
        raise HTTPException(status_code=CREDS, detail="Invalid or expired token")
    username = payload.get("sub")
    if not isinstance(username, str):
        raise HTTPException(status_code=CREDS, detail="Invalid token payload")
    return username


def require_admin(username: str = Depends(get_current_user)) -> str:
    """Require the admin user."""
    settings = get_settings()
    if username != settings.admin_username:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return username


def make_token(username: str) -> str:
    """Create a 7-day access token for the given user."""
    settings = get_settings()
    return auth.create_access_token(
        {"sub": username}, expires_delta=timedelta(minutes=settings.jwt_expire_minutes)
    )
