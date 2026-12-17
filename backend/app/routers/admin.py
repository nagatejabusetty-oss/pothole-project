from fastapi import APIRouter, Depends, HTTPException

from app.auth import USER_COLS, require_role
from app.db import connect
from app.routers.auth import create_user
from app.schemas import AdminUserIn, UserOut, UserPatch

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_role("admin"))])


@router.get("/users", response_model=list[UserOut])
def list_users():
    with connect() as conn:
        return conn.execute(f"SELECT {USER_COLS} FROM users ORDER BY id").fetchall()


@router.post("/users", response_model=UserOut, status_code=201)
def add_user(body: AdminUserIn):
    return create_user(body.email, body.password, body.name, body.role)


@router.patch("/users/{user_id}", response_model=UserOut)
def patch_user(user_id: int, body: UserPatch):
    with connect() as conn:
        row = conn.execute(f"UPDATE users SET is_active = %s WHERE id = %s RETURNING {USER_COLS}",
                           (body.is_active, user_id)).fetchone()
    if row is None:
        raise HTTPException(404, "user not found")
    return row
