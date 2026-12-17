from fastapi import APIRouter, Depends, HTTPException

from app.auth import USER_COLS, require_role
from app.db import connect
from app.routers.auth import create_user
from app.schemas import AdminUserIn, SettingIn, SettingOut, UserOut, UserPatch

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


# setting -> (type, min, max). The API refuses values outside these limits.
SETTING_RULES = {
    "vehicle_threshold": (int, 1, 100),
    "cluster_radius_m": (float, 1, 50),     # grid-cell lock assumes <= 50 m (services/cluster.py)
    "filter_radius_m": (float, 0, 200),
    "merge_gap_s": (float, 0, 10),
    "nearby_radius_km": (float, 0.1, 100),
    "warn_radius_m": (float, 10, 5000),
    "min_confidence": (float, 0, 1),
}


@router.get("/settings", response_model=list[SettingOut])
def list_settings():
    with connect() as conn:
        return conn.execute("SELECT key, value, updated_at FROM settings ORDER BY key").fetchall()


@router.put("/settings/{key}", response_model=SettingOut)
def put_setting(key: str, body: SettingIn):
    if key not in SETTING_RULES:
        raise HTTPException(404, "unknown setting")
    kind, lo, hi = SETTING_RULES[key]
    try:
        v = kind(body.value.strip())
    except ValueError:
        raise HTTPException(422, f"{key} must be a{'n integer' if kind is int else ' number'}")
    if not lo <= v <= hi:
        raise HTTPException(422, f"{key} must be between {lo} and {hi}")
    with connect() as conn:
        return conn.execute("UPDATE settings SET value = %s, updated_at = now() WHERE key = %s "
                            "RETURNING key, value, updated_at", (str(v), key)).fetchone()
