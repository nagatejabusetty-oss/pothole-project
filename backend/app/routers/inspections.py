from fastapi import APIRouter, Depends

from app.auth import require_role
from app.db import connect
from app.routers.potholes import P_COLS
from app.schemas import PotholeOut

router = APIRouter(prefix="/inspections", tags=["inspections"])


@router.get("/queue", response_model=list[PotholeOut])
def queue(user: dict = Depends(require_role("inspector", "admin"))):
    """Potholes waiting for inspection (pending_inspection + reopened), oldest first.
    Inspector: only the ones assigned to them. Admin: all."""
    with connect() as conn:
        return conn.execute(
            f"SELECT {P_COLS} FROM potholes p WHERE p.status IN ('pending_inspection', 'reopened') "
            "AND (%(admin)s OR p.assigned_inspector_id = %(uid)s) ORDER BY p.status_changed_at, p.id",
            {"admin": user["role"] == "admin", "uid": user["id"]}).fetchall()
