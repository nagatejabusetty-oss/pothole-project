"""Passwords (bcrypt), JWT tokens, current user, role checks.

    user = Depends(get_current_user)            any logged-in active user
    user = Depends(require_role("admin"))       only these roles (else 403)
"""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

from app.config import settings
from app.db import connect

_hasher = PasswordHash((BcryptHasher(rounds=settings.bcrypt_rounds),))
_bearer = HTTPBearer(auto_error=False)  # we raise 401 ourselves (FastAPI would say 403)
ALGORITHM = "HS256"
USER_COLS = "id, email, name, role, is_active, created_at"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)


def _secret() -> str:
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET is missing or shorter than 32 characters (set it in backend/.env)")
    return settings.jwt_secret


def create_token(user: dict) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user["id"]), "role": user["role"], "iat": now,
               "exp": now + timedelta(minutes=settings.jwt_expire_min)}
    return jwt.encode(payload, _secret(), algorithm=ALGORITHM)


def _unauthorized(msg: str) -> HTTPException:
    return HTTPException(401, msg, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if cred is None:
        raise _unauthorized("not logged in")
    try:
        payload = jwt.decode(cred.credentials, _secret(), algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized("invalid or expired token")
    # Read the user every time: a deactivated user is locked out at once, and the role is never
    # taken from the token alone.
    with connect() as conn:
        user = conn.execute(f"SELECT {USER_COLS} FROM users WHERE id = %s", (user_id,)).fetchone()
    if user is None or not user["is_active"]:
        raise _unauthorized("user not found or inactive")
    return user


def require_role(*roles: str):
    def _check(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, f"needs role: {' or '.join(roles)}")
        return user
    return _check
