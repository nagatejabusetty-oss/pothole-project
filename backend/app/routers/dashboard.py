from fastapi import APIRouter, Depends, Query

from app.auth import require_role
from app.db import connect, get_setting
from app.schemas import DashboardOut

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
STATUSES = ["detected", "pending_inspection", "confirmed", "rejected", "repair_scheduled", "fixed", "reopened"]
TODAY_TZ = "Asia/Kolkata"  # "today" = Indian calendar day
AREA = ("WITH area AS (SELECT * FROM potholes WHERE ST_DWithin(geom, "
        "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(m)s)) ")
NEAR_REPORT = "ST_DWithin(r.geom, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(m)s)"
TODAY = f"r.detected_at >= (date_trunc('day', now() AT TIME ZONE '{TODAY_TZ}') AT TIME ZONE '{TODAY_TZ}')"


@router.get("/summary", response_model=DashboardOut, dependencies=[Depends(require_role("inspector", "admin"))])
def summary(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
            radius_km: float | None = Query(default=None, gt=0, le=100)):
    with connect() as conn:
        r_km = radius_km or get_setting(conn, "nearby_radius_km")
        a = {"lat": lat, "lon": lon, "m": r_km * 1000}
        by_status = dict.fromkeys(STATUSES, 0)
        for row in conn.execute(AREA + "SELECT status, count(*) AS n FROM area GROUP BY status", a):
            by_status[row["status"]] = row["n"]
        by_level = dict.fromkeys(["low", "medium", "high"], 0)
        for row in conn.execute(AREA + "SELECT severity_level, count(*) AS n FROM area "
                                "WHERE status NOT IN ('fixed', 'rejected') AND severity_level IS NOT NULL "
                                "GROUP BY severity_level", a):
            by_level[row["severity_level"]] = row["n"]
        vehicles = conn.execute(AREA + "SELECT count(DISTINCT r.vehicle_id) AS n FROM reports r "
                                "JOIN area ON area.id = r.pothole_id WHERE r.filtered_reason IS NULL", a).fetchone()["n"]
        today = conn.execute(
            "SELECT count(*) FILTER (WHERE r.filtered_reason IS NULL) AS detections, "
            "count(*) FILTER (WHERE r.filtered_reason IS NOT NULL) AS filtered "
            f"FROM reports r WHERE {NEAR_REPORT} AND {TODAY}", a).fetchone()
        days = conn.execute(
            AREA + "SELECT avg(extract(epoch FROM f.created_at - s.created_at)) / 86400 AS d "
            "FROM pothole_events f JOIN LATERAL (SELECT created_at FROM pothole_events s "
            "  WHERE s.pothole_id = f.pothole_id AND s.to_status IN ('pending_inspection', 'reopened') "
            "  AND s.created_at <= f.created_at ORDER BY s.created_at DESC LIMIT 1) s ON TRUE "
            "WHERE f.to_status = 'fixed' AND f.pothole_id IN (SELECT id FROM area)", a).fetchone()["d"]
    return {"lat": lat, "lon": lon, "radius_km": r_km, "total": sum(by_status.values()), "by_status": by_status,
            "by_level": by_level, "vehicles_affected": vehicles, "detections_today": today["detections"],
            "filtered_today": today["filtered"],
            "pending_inspections": by_status["pending_inspection"] + by_status["reopened"],
            "avg_days_to_fix": None if days is None else round(float(days), 2)}
