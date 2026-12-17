from fastapi import APIRouter, Depends

from app.auth import require_role
from app.db import connect
from app.schemas import VehicleIn, VehicleOut

router = APIRouter(prefix="/vehicles", tags=["vehicles"])
COLS = "id, type, label, simulated, created_at"


@router.post("", response_model=VehicleOut, status_code=201)
def add_vehicle(body: VehicleIn, user: dict = Depends(require_role("driver"))):
    with connect() as conn:
        return conn.execute(
            f"INSERT INTO vehicles (owner_id, type, label, simulated) VALUES (%s, %s, %s, %s) RETURNING {COLS}",
            (user["id"], body.type, body.label, body.simulated)).fetchone()


@router.get("/me", response_model=list[VehicleOut])
def my_vehicles(user: dict = Depends(require_role("driver"))):
    with connect() as conn:
        return conn.execute(f"SELECT {COLS} FROM vehicles WHERE owner_id = %s ORDER BY id",
                            (user["id"],)).fetchall()
