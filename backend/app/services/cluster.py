"""Steps 7-10: join or create a pothole, update its stats, threshold -> status, severity growth.

Locks (so two servers never make two potholes for one spot):
  the batch first locks every grid cell (0.001 deg, about 100 m) around each report, 3 x 3 neighbours,
  in sorted order, BEFORE saving reports. Two reports within cluster_radius_m are always in the same or
  neighbouring cells, so their transactions share a lock and run one after the other. Sorted order = no
  deadlock. Then the pothole row itself is locked with SELECT ... FOR UPDATE.
"""
import math
from datetime import timedelta

from app.db import get_setting
from app.model import severity_level
from app.services import notify
from app.services.status import change_status

CELL_DEG = 0.001        # must stay much bigger than cluster_radius_m (settings cap it at 50 m)
LEVEL_RANK = {"low": 0, "medium": 1, "high": 2}
GROWTH_WINDOW = timedelta(days=7)


def cell_keys(lat: float, lon: float) -> set[tuple[int, int]]:
    ix, iy = math.floor(lat / CELL_DEG), math.floor(lon / CELL_DEG)
    return {(ix + dx, iy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}


def lock_cells(conn, points: list[tuple[float, float]]) -> None:
    keys = set()
    for lat, lon in points:
        keys |= cell_keys(lat, lon)
    for a, b in sorted(keys):  # two-int advisory key space (separate from the one-bigint keys)
        conn.execute("SELECT pg_advisory_xact_lock(%s, %s)", (a, b))


def attach_report(conn, report_id: int) -> int:
    """Join the nearest pothole within cluster_radius_m, or create one. Returns the pothole id."""
    rep = conn.execute("SELECT id, pothole_id, geom, detected_at, speed_band FROM reports WHERE id = %s",
                       (report_id,)).fetchone()
    pid = rep["pothole_id"]
    if pid is None:
        radius = get_setting(conn, "cluster_radius_m")
        # Find first, then lock by id (FOR UPDATE on a nearest-neighbour scan fails in Postgres).
        # Safe: the grid-cell locks already stop another batch creating / joining here meanwhile.
        near = conn.execute(
            "SELECT id FROM potholes WHERE ST_DWithin(geom, %(g)s::geography, %(r)s) "
            "ORDER BY geom <-> %(g)s::geography LIMIT 1", {"g": rep["geom"], "r": radius}).fetchone()
        if near:
            pid = near["id"]
            conn.execute("SELECT id FROM potholes WHERE id = %s FOR UPDATE", (pid,))
        else:
            pid = conn.execute(
                "INSERT INTO potholes (geom, first_seen, last_seen) VALUES (%(g)s::geography, %(at)s, %(at)s) "
                "RETURNING id", {"g": rep["geom"], "at": rep["detected_at"]}).fetchone()["id"]
        conn.execute("UPDATE reports SET pothole_id = %s WHERE id = %s", (pid, report_id))
    else:
        conn.execute("SELECT id FROM potholes WHERE id = %s FOR UPDATE", (pid,))
    update_stats(conn, pid)
    check_threshold(conn, pid)
    check_growth(conn, pid, rep["speed_band"], now=rep["detected_at"])
    return pid


def update_stats(conn, pothole_id: int) -> None:
    """Step 8. Counts use only unfiltered reports. Centre = centroid of its reports."""
    s = conn.execute(
        "SELECT count(*) AS n, count(DISTINCT vehicle_id) AS v, avg(severity) AS avg, max(severity) AS max, "
        "min(detected_at) AS first, max(detected_at) AS last, "
        "ST_Centroid(ST_Collect(geom::geometry))::geography AS c "
        "FROM reports WHERE pothole_id = %s AND filtered_reason IS NULL", (pothole_id,)).fetchone()
    conn.execute(
        "UPDATE potholes SET report_count = %(n)s, vehicle_count = %(v)s, avg_severity = %(avg)s, "
        "max_severity = %(max)s, severity_level = %(lvl)s, first_seen = least(first_seen, %(first)s), "
        "last_seen = %(last)s, geom = %(c)s WHERE id = %(id)s",
        {**s, "lvl": severity_level(s["avg"]), "id": pothole_id})


def check_threshold(conn, pothole_id: int) -> None:
    """Step 9. detected -> pending_inspection; fixed / rejected -> reopened (only reports AFTER the change)."""
    p = conn.execute("SELECT status, status_changed_at, vehicle_count FROM potholes WHERE id = %s",
                     (pothole_id,)).fetchone()
    if p["status"] == "detected":
        n, to = p["vehicle_count"], "pending_inspection"
    elif p["status"] in ("fixed", "rejected"):
        n = conn.execute(
            "SELECT count(DISTINCT vehicle_id) AS n FROM reports WHERE pothole_id = %s "
            "AND filtered_reason IS NULL AND detected_at > %s", (pothole_id, p["status_changed_at"])).fetchone()["n"]
        to = "reopened"
    else:
        return
    if n >= get_setting(conn, "vehicle_threshold"):
        change_status(conn, pothole_id, to, actor_id=None, note=f"{n} different vehicles reported it", vehicles=n)


def check_growth(conn, pothole_id: int, band: str | None, now) -> None:
    """Step 10. Average severity of the last 7 days vs before, SAME speed band. Up a level -> notify admins
    (at most once per 7 days per pothole). Growth over weeks in the demo is SIMULATED (seed script)."""
    if band is None:
        return
    status = conn.execute("SELECT status FROM potholes WHERE id = %s", (pothole_id,)).fetchone()["status"]
    if status in ("fixed", "rejected"):
        return
    r = conn.execute(
        "SELECT avg(severity) FILTER (WHERE detected_at > %(cut)s) AS recent, "
        "avg(severity) FILTER (WHERE detected_at <= %(cut)s) AS before "
        "FROM reports WHERE pothole_id = %(p)s AND speed_band = %(b)s AND filtered_reason IS NULL "
        "AND detected_at <= %(now)s",
        {"cut": now - GROWTH_WINDOW, "p": pothole_id, "b": band, "now": now}).fetchone()
    if r["recent"] is None or r["before"] is None:
        return
    old, new = severity_level(r["before"]), severity_level(r["recent"])
    if LEVEL_RANK[new] <= LEVEL_RANK[old]:
        return
    recent_note = conn.execute(
        "SELECT 1 FROM notifications WHERE pothole_id = %s AND type = 'severity_grew' "
        "AND created_at > now() - interval '7 days'", (pothole_id,)).fetchone()
    if recent_note is None:
        notify.send(conn, notify.admin_ids(conn), pothole_id, "severity_grew",
                    f"Pothole #{pothole_id}: jolts in the {band} speed band grew from {old} to {new} "
                    f"(last 7 days vs before).")
