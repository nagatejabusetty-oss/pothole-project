"""Potholes: map, list, detail, history, and the inspector / admin workflow actions.
Every status change goes through services/status.change_status (wrong move -> 409)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user, require_role
from app.db import connect, get_setting
from app.services import notify
from app.schemas import (AssignIn, FixedIn, HistoryRow, InspectionIn, InspectionResult, NearbyOut, PotholeDetail,
                         PotholeOut, ScheduleRepairIn)
from app.services.status import PotholeNotFound, change_status

router = APIRouter(prefix="/potholes", tags=["potholes"])

P_COLS = ("p.id, ST_Y(p.geom::geometry) AS lat, ST_X(p.geom::geometry) AS lon, p.status, p.report_count, "
          "p.vehicle_count, p.avg_severity, p.max_severity, p.severity_level, p.assigned_inspector_id, "
          "p.repair_due_date, p.first_seen, p.last_seen, p.status_changed_at")
DRIVER_STATUSES = ("confirmed", "repair_scheduled")
ALL_STATUSES = {"detected", "pending_inspection", "confirmed", "rejected", "repair_scheduled", "fixed", "reopened"}
ASSIGNABLE = ("pending_inspection", "reopened", "confirmed", "repair_scheduled")
POINT = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography"


def get_pothole(conn, pothole_id: int, lock: bool = False):
    row = conn.execute(f"SELECT {P_COLS} FROM potholes p WHERE p.id = %s" + (" FOR UPDATE" if lock else ""),
                       (pothole_id,)).fetchone()
    if row is None:
        raise PotholeNotFound()
    return row


def _assigned_or_admin(user: dict, pothole: dict) -> None:
    if user["role"] != "admin" and pothole["assigned_inspector_id"] != user["id"]:
        raise HTTPException(403, "only the assigned inspector or an admin")


# NOTE: /nearby must be declared before /{pothole_id}
@router.get("/nearby", response_model=list[NearbyOut])
def nearby(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
           radius_km: float | None = Query(default=None, gt=0, le=50),
           user: dict = Depends(get_current_user)):
    """Potholes within radius_km, nearest first (max 500). Drivers get only confirmed + repair_scheduled."""
    with connect() as conn:
        r = radius_km or get_setting(conn, "nearby_radius_km")
        only = DRIVER_STATUSES if user["role"] == "driver" else tuple(ALL_STATUSES)
        return conn.execute(
            f"SELECT {P_COLS}, ST_Distance(p.geom, {POINT}) AS distance_m FROM potholes p "
            f"WHERE ST_DWithin(p.geom, {POINT}, %(m)s) AND p.status = ANY(%(only)s) "
            "ORDER BY distance_m LIMIT 500",
            {"lat": lat, "lon": lon, "m": r * 1000, "only": list(only)}).fetchall()


def _parse_bbox(bbox: str) -> tuple[float, ...]:
    try:
        w, s, e, n = (float(x) for x in bbox.split(","))
    except ValueError:
        raise HTTPException(422, "bbox must be west,south,east,north (4 numbers)")
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise HTTPException(422, "bbox must be west,south,east,north with west < east and south < north")
    return w, s, e, n


@router.get("", response_model=list[PotholeOut], dependencies=[Depends(require_role("inspector", "admin"))])
def list_potholes(status: str | None = Query(default=None, description="comma list, e.g. confirmed,detected"),
                  bbox: str | None = Query(default=None, description="west,south,east,north"),
                  limit: int = Query(default=200, ge=1, le=1000), offset: int = Query(default=0, ge=0)):
    where, args = ["TRUE"], {"limit": limit, "offset": offset}
    if status:
        wanted = [s.strip() for s in status.split(",") if s.strip()]
        bad = [s for s in wanted if s not in ALL_STATUSES]
        if bad:
            raise HTTPException(422, f"unknown status: {bad}")
        where.append("p.status = ANY(%(st)s)")
        args["st"] = wanted
    if bbox:
        args["w"], args["s"], args["e"], args["n"] = _parse_bbox(bbox)
        where.append("p.geom && ST_MakeEnvelope(%(w)s, %(s)s, %(e)s, %(n)s, 4326)::geography")
    with connect() as conn:
        return conn.execute(f"SELECT {P_COLS} FROM potholes p WHERE {' AND '.join(where)} "
                            "ORDER BY p.last_seen DESC, p.id LIMIT %(limit)s OFFSET %(offset)s", args).fetchall()


@router.get("/{pothole_id}", response_model=PotholeDetail, dependencies=[Depends(require_role("inspector", "admin"))])
def pothole_detail(pothole_id: int):
    """Pothole + its last 100 reports + inspections + status events."""
    with connect() as conn:
        p = get_pothole(conn, pothole_id)
        p["reports"] = conn.execute(
            "SELECT id, vehicle_id, ST_Y(geom::geometry) AS lat, ST_X(geom::geometry) AS lon, detected_at, severity, "
            "severity_level, confidence, speed_kmh, speed_band, simulated FROM reports "
            "WHERE pothole_id = %s AND filtered_reason IS NULL ORDER BY detected_at DESC LIMIT 100",
            (pothole_id,)).fetchall()
        p["inspections"] = conn.execute(
            "SELECT i.id, i.pothole_id, i.inspector_id, u.name AS inspector_name, i.verdict, i.observed_level, "
            "i.notes, i.inspected_at FROM inspections i JOIN users u ON u.id = i.inspector_id "
            "WHERE i.pothole_id = %s ORDER BY i.inspected_at DESC", (pothole_id,)).fetchall()
        p["events"] = conn.execute(
            "SELECT e.id, e.from_status, e.to_status, e.actor_id, u.name AS actor_name, e.note, e.created_at "
            "FROM pothole_events e LEFT JOIN users u ON u.id = e.actor_id "
            "WHERE e.pothole_id = %s ORDER BY e.created_at, e.id", (pothole_id,)).fetchall()
    return p


@router.get("/{pothole_id}/history", response_model=list[HistoryRow], dependencies=[Depends(require_role("inspector", "admin"))])
def pothole_history(pothole_id: int):
    """Severity per day (UTC) and speed band. Compare a band with itself only (faster = bigger jolt)."""
    with connect() as conn:
        get_pothole(conn, pothole_id)
        return conn.execute(
            "SELECT (detected_at AT TIME ZONE 'UTC')::date AS day, speed_band, count(*) AS reports, "
            "avg(severity) AS avg_severity, max(severity) AS max_severity FROM reports "
            "WHERE pothole_id = %s AND filtered_reason IS NULL GROUP BY 1, 2 ORDER BY 1, 2",
            (pothole_id,)).fetchall()


@router.post("/{pothole_id}/inspections", response_model=InspectionResult, status_code=201)
def inspect(pothole_id: int, body: InspectionIn, user: dict = Depends(require_role("inspector", "admin"))):
    """real -> confirmed, fake -> rejected. Only the assigned inspector or an admin."""
    with connect() as conn:
        p = get_pothole(conn, pothole_id, lock=True)
        _assigned_or_admin(user, p)
        change_status(conn, pothole_id, "confirmed" if body.verdict == "real" else "rejected", user["id"],
                      f"inspection: {body.verdict}")  # raises 409 before anything is saved
        ins = conn.execute(
            "INSERT INTO inspections (pothole_id, inspector_id, verdict, observed_level, notes) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id, pothole_id, inspector_id, verdict, observed_level, notes, "
            "inspected_at", (pothole_id, user["id"], body.verdict, body.observed_level, body.notes)).fetchone()
        ins["inspector_name"] = user["name"]
        return {"inspection": ins, "pothole": get_pothole(conn, pothole_id)}


@router.patch("/{pothole_id}/assign", response_model=PotholeOut)
def assign(pothole_id: int, body: AssignIn, user: dict = Depends(require_role("admin"))):
    with connect() as conn:
        p = get_pothole(conn, pothole_id, lock=True)
        insp = conn.execute("SELECT id FROM users WHERE id = %s AND role = 'inspector' AND is_active",
                            (body.inspector_id,)).fetchone()
        if insp is None:
            raise HTTPException(422, "inspector_id is not an active inspector")
        if p["status"] not in ASSIGNABLE:
            raise HTTPException(409, f"cannot assign an inspector while status is {p['status']}")
        conn.execute("UPDATE potholes SET assigned_inspector_id = %s WHERE id = %s", (body.inspector_id, pothole_id))
        notify.send(conn, [body.inspector_id], pothole_id, "inspection_assigned",
                    f"You were assigned to inspect pothole #{pothole_id}.")
        return get_pothole(conn, pothole_id)


@router.patch("/{pothole_id}/schedule-repair", response_model=PotholeOut)
def schedule_repair(pothole_id: int, body: ScheduleRepairIn, user: dict = Depends(require_role("admin"))):
    if body.repair_due_date < date.today():
        raise HTTPException(422, "repair_due_date is in the past")
    with connect() as conn:
        get_pothole(conn, pothole_id, lock=True)
        conn.execute("UPDATE potholes SET repair_due_date = %s WHERE id = %s", (body.repair_due_date, pothole_id))
        change_status(conn, pothole_id, "repair_scheduled", user["id"], f"repair due {body.repair_due_date}")
        return get_pothole(conn, pothole_id)


@router.patch("/{pothole_id}/fixed", response_model=PotholeOut)
def mark_fixed(pothole_id: int, body: FixedIn, user: dict = Depends(require_role("inspector", "admin"))):
    with connect() as conn:
        p = get_pothole(conn, pothole_id, lock=True)
        _assigned_or_admin(user, p)
        change_status(conn, pothole_id, "fixed", user["id"], body.note)
        return get_pothole(conn, pothole_id)
