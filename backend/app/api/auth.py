"""Auth endpoints: login + refresh + whoami."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import authenticate_user, get_current_user
from app.config import get_settings
from app.core import auth as jwt_auth
from app.core.ratelimit import make_limiter
from app.db import get_db
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    WhoamiResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _issue_tokens(username: str) -> TokenResponse:
    settings = get_settings()
    access = jwt_auth.create_access_token(
        {"sub": username}, expires_delta=timedelta(minutes=settings.jwt_expire_minutes)
    )
    refresh = jwt_auth.create_refresh_token(
        {"sub": username},
        expires_delta=timedelta(days=settings.jwt_refresh_expire_days),
    )
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.jwt_expire_minutes * 60,
        username=username,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    _rl: None = Depends(make_limiter(get_settings().login_rate_limit)),
) -> TokenResponse:
    user = authenticate_user(db, payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return _issue_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    body: RefreshRequest,
    _rl: None = Depends(make_limiter(get_settings().refresh_rate_limit)),
) -> TokenResponse:
    """Exchange a valid refresh token for a fresh access + refresh pair.

    The refresh token is type-checked; access tokens are rejected here.
    """
    payload = jwt_auth.decode_refresh_token(body.refresh_token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )
    username = payload.get("sub")
    if not isinstance(username, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh payload"
        )
    return _issue_tokens(username)


@router.get("/whoami", response_model=WhoamiResponse)
def whoami(username: str = Depends(get_current_user)) -> WhoamiResponse:
    settings = get_settings()
    return WhoamiResponse(username=username, is_admin=username == settings.admin_username)
