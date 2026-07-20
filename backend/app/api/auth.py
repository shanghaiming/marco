"""Auth endpoints: login + whoami."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import authenticate_user, get_current_user, make_token
from app.config import get_settings
from app.db import get_db
from app.schemas.auth import LoginRequest, TokenResponse, WhoamiResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = authenticate_user(db, payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    settings = get_settings()
    token = make_token(user)
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_expire_minutes * 60,
        username=user,
    )


@router.get("/whoami", response_model=WhoamiResponse)
def whoami(username: str = Depends(get_current_user)) -> WhoamiResponse:
    settings = get_settings()
    return WhoamiResponse(username=username, is_admin=username == settings.admin_username)
