from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.core.security import verify_password, create_access_token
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
    token = create_access_token({"user_id": user.id, "email": user.email, "role": user.role})
    record_audit(db, user, "auth.login_success", "user", user.id, request)
    return TokenResponse(access_token=token, user_id=user.id, full_name=user.full_name, role=user.role)
