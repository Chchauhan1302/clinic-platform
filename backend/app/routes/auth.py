from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import User
from app.schemas.auth import LoginRequest, TokenResponse, RefreshRequest, AccessTokenResponse
from app.core.security import verify_password, create_access_token, create_refresh_token, decode_token
from app.services.audit import record_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        # Actor is None — identity isn't established on a failed login.
        record_audit(db, None, "auth.login_failure", "user", None, request)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account inactive")
    claims = {"user_id": user.id, "email": user.email, "role": user.role, "ver": user.token_version}
    access = create_access_token(claims)
    refresh = create_refresh_token({"user_id": user.id, "ver": user.token_version})
    record_audit(db, user, "auth.login_success", "user", user.id, request)
    return TokenResponse(access_token=access, refresh_token=refresh,
                         user_id=user.id, full_name=user.full_name, role=user.role)


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    """Exchange a valid refresh token for a new short-lived access token.
    Re-validates the user so a deactivated or revoked user cannot mint tokens."""
    payload = decode_token(body.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.query(User).filter(User.id == payload.get("user_id")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    if payload.get("ver", 0) != user.token_version:
        raise HTTPException(status_code=401, detail="Refresh token revoked")
    access = create_access_token(
        {"user_id": user.id, "email": user.email, "role": user.role, "ver": user.token_version}
    )
    return AccessTokenResponse(access_token=access)
