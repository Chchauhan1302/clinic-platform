"""Verify the clinic's JWT (issued by File 1) and extract role + user_id."""
from fastapi import HTTPException, Header
from jose import JWTError, jwt
from app.config import settings


def get_principal(authorization: str | None = Header(None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    role = payload.get("role")
    user_id = payload.get("user_id")
    if role not in ("doctor", "admin"):
        # assistants and public cannot use the NL query layer
        raise HTTPException(status_code=403, detail="Only doctors and admins may query")
    if not user_id:
        raise HTTPException(status_code=401, detail="Token missing user_id")
    return {"role": role, "user_id": user_id}
