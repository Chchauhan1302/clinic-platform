from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.security import decode_token
from app.models.db_models import User
from app.database import get_db

bearer = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    # Reject refresh tokens used as access tokens (defeats short-lived access).
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    user = db.query(User).filter(User.id == payload.get("user_id")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found")
    # Revocation check: token must carry the user's current version. Bumping
    # User.token_version instantly invalidates every token issued before the bump.
    if payload.get("ver", 0) != user.token_version:
        raise HTTPException(status_code=401, detail="Token revoked")
    return user


def require_role(*allowed_roles: str):
    """Dependency factory: restrict an endpoint to given roles. Admin always allowed."""
    def checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role != "admin" and current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Requires one of roles: {', '.join(allowed_roles)}",
            )
        return current_user
    return checker
