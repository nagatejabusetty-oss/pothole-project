from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation

from app.auth import USER_COLS, create_token, get_current_user, hash_password, verify_password
from app.db import connect
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def create_user(email: str, password: str, name: str, role: str) -> dict:
    try:
        with connect() as conn:
            return conn.execute(
                f"INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s) "
                f"RETURNING {USER_COLS}", (email, hash_password(password), name, role)).fetchone()
    except UniqueViolation:
        raise HTTPException(409, "email already registered")


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn):
    """Public sign-up. Always makes a DRIVER (inspectors/admins are created by an admin)."""
    return create_user(body.email, body.password, body.name, "driver")


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn):
    with connect() as conn:
        row = conn.execute(f"SELECT {USER_COLS}, password_hash FROM users WHERE email = %s",
                           (body.email.lower(),)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "wrong email or password")
    if not row["is_active"]:
        raise HTTPException(401, "user is inactive")
    return {"access_token": create_token(row), "token_type": "bearer", "user": row}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    return user
