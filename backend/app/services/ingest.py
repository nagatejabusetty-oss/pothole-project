"""Process ONE sensor batch (rules: .claude/rules/backend.md -> "Processing one batch").

    1 resample to 100 Hz   2 cut 2 s windows, step 0.25 s, skip gaps > 0.2 s   3 model on each window
    4 GPS at window centre (no fix -> drop)   5 merge one vehicle's pothole windows into reports
    6 OSM filter (speed bump / toll gate)     7-10 clustering, stats, status, growth: app/services/cluster.py

Steps 1-4 are pure functions (no DB). Steps 5+ run in ONE transaction.
"""
import logging
from datetime import timedelta

import numpy as np

from app.db import connect, get_setting
from app.model import predict_window, severity_level
from app.services.cluster import attach_report, lock_cells

log = logging.getLogger(__name__)

HZ = 100
DT_MS = 1000 / HZ           # 10 ms
WIN = 2 * HZ                # 200 samples = 2 s
STEP = HZ // 4              # 25 samples = 0.25 s
MAX_RAW_GAP_MS = 200        # bigger hole in the raw data -> skip windows over it
MAX_GPS_DIST_MS = 5000      # nearest GPS fix must be within 5 s of the window centre
EDGE_MERGE_M = 15           # batch edge: also merge with the vehicle's last report within this distance
VEHICLE_LOCK_NS = 1_000_000_000_000  # advisory lock key = this + vehicle_id (one vehicle at a time)
CHANNELS = ["ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z"]


# ---------- steps 1-4: pure functions ----------

def resample(t_ms, channels: dict) -> tuple[np.ndarray, dict]:
    """Linear interpolation onto an exact 100 Hz grid from the first to the last sample time."""
    t = np.asarray(t_ms, dtype=float)
    grid = t[0] + np.arange(int((t[-1] - t[0]) // DT_MS) + 1) * DT_MS
    return grid, {c: np.interp(grid, t, np.asarray(v, dtype=float)) for c, v in channels.items()}


def window_starts(t_raw_ms, grid: np.ndarray) -> list[int]:
    """Start index of every 2 s window (step 0.25 s) that does not cover a raw gap > 0.2 s."""
    t = np.asarray(t_raw_ms, dtype=float)
    gaps = np.flatnonzero(np.diff(t) > MAX_RAW_GAP_MS)
    gap_from, gap_to = t[gaps], t[gaps + 1]
    starts = []
    for s in range(0, len(grid) - WIN + 1, STEP):
        w0, w1 = grid[s], grid[s + WIN - 1]
        if not np.any((w0 < gap_to) & (w1 > gap_from)):
            starts.append(s)
    return starts


def gps_at(gps: list[dict], centre_ms: float):
    """(lat, lon, speed_mps or None) at a time, interpolated between fixes. None if no fix near."""
    if not gps:
        return None
    fixes = sorted(gps, key=lambda g: g["t"])
    ts = np.array([g["t"] for g in fixes], dtype=float)
    if centre_ms < ts[0] or centre_ms > ts[-1]:
        g = fixes[0] if centre_ms < ts[0] else fixes[-1]
        if abs(g["t"] - centre_ms) > MAX_GPS_DIST_MS:
            return None
        return g["lat"], g["lon"], g.get("speed_mps")
    i = int(np.searchsorted(ts, centre_ms, side="right")) - 1
    i = min(i, len(fixes) - 2) if len(fixes) > 1 else 0
    a, b = fixes[i], fixes[min(i + 1, len(fixes) - 1)]
    if b["t"] == a["t"]:
        return a["lat"], a["lon"], a.get("speed_mps")
    if min(centre_ms - a["t"], b["t"] - centre_ms) > MAX_GPS_DIST_MS:
        return None  # inside a long GPS gap
    k = (centre_ms - a["t"]) / (b["t"] - a["t"])
    sa, sb = a.get("speed_mps"), b.get("speed_mps")
    speed = None if sa is None or sb is None else sa + k * (sb - sa)
    return a["lat"] + k * (b["lat"] - a["lat"]), a["lon"] + k * (b["lon"] - a["lon"]), speed


def merge_hits(hits: list[dict], gap_s: float) -> list[dict]:
    """Pothole windows of ONE vehicle closer than gap_s -> one report.
    Report = position/speed/time of its strongest window, max severity, max confidence."""
    groups: list[list[dict]] = []
    for h in sorted(hits, key=lambda h: h["centre_ms"]):
        if groups and h["centre_ms"] - groups[-1][-1]["centre_ms"] <= gap_s * 1000:
            groups[-1].append(h)
        else:
            groups.append([h])
    out = []
    for g in groups:
        top = max(g, key=lambda h: h["severity"])
        out.append({**top, "confidence": max(h["confidence"] for h in g), "first_ms": g[0]["centre_ms"],
                    "windows": len(g)})
    return out


def speed_band(kmh):
    if kmh is None:
        return None
    return "slow" if kmh < 30 else ("mid" if kmh <= 60 else "fast")


def analyse(batch, min_confidence: float) -> tuple[int, int, list[dict]]:
    """Steps 1-4. Returns (window_count, pothole_windows, pothole hits that have a GPS position)."""
    s = batch.samples
    grid, data = resample(s.t, {c: getattr(s, c) for c in CHANNELS})
    starts = window_starts(s.t, grid)
    gps = [g.model_dump() for g in batch.gps]
    hits, pothole_windows = [], 0
    for st in starts:
        window = {c: data[c][st:st + WIN].tolist() for c in CHANNELS}
        out = predict_window(window)
        if out["label"] != "pothole" or out["confidence"] < min_confidence:
            continue
        pothole_windows += 1
        centre = float((grid[st] + grid[st + WIN - 1]) / 2)
        pos = gps_at(gps, centre)
        if pos is None:
            continue  # no GPS fix -> drop the window
        hits.append({"centre_ms": centre, "severity": out["severity"], "confidence": out["confidence"],
                     "lat": pos[0], "lon": pos[1], "speed_mps": pos[2]})
    return len(starts), pothole_windows, hits


# ---------- steps 5-11: database ----------


def _osm_reason(conn, lat, lon, radius_m) -> str | None:
    row = conn.execute(
        "SELECT type FROM osm_features "
        "WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(r)s) "
        "ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography LIMIT 1",
        {"lat": lat, "lon": lon, "r": radius_m}).fetchone()
    if row is None:
        return None
    return "near_speed_bump" if row["type"] == "speed_bump" else "near_toll"


def _merge_with_last_report(conn, vehicle_id, rep, detected_at, gap_s) -> int | None:
    """Batch edge: same pass split over two batches -> update the vehicle's last report instead."""
    row = conn.execute(
        "SELECT id FROM reports WHERE vehicle_id = %(v)s "
        "AND abs(extract(epoch FROM (detected_at - %(at)s))) <= %(gap)s "
        "AND ST_DWithin(geom, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(m)s) "
        "ORDER BY detected_at DESC LIMIT 1",
        {"v": vehicle_id, "at": detected_at, "gap": gap_s, "lat": rep["lat"], "lon": rep["lon"],
         "m": EDGE_MERGE_M}).fetchone()
    if row is None:
        return None
    conn.execute(
        "UPDATE reports SET severity = greatest(severity, %(s)s), confidence = greatest(confidence, %(c)s) "
        "WHERE id = %(id)s", {"s": rep["severity"], "c": rep["confidence"], "id": row["id"]})
    sev = conn.execute("SELECT severity FROM reports WHERE id = %s", (row["id"],)).fetchone()["severity"]
    conn.execute("UPDATE reports SET severity_level = %s WHERE id = %s", (severity_level(sev), row["id"]))
    return row["id"]


def save_reports(conn, batch_id: int, batch, vehicle: dict, hits: list[dict]) -> int:
    """Steps 5-10. Caller owns the transaction. Returns reports created.
    Lock order (always the same, so no deadlock): this vehicle, then every grid cell of the batch."""
    gap_s = get_setting(conn, "merge_gap_s")
    filter_m = get_setting(conn, "filter_radius_m")
    reports = merge_hits(hits, gap_s)
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (VEHICLE_LOCK_NS + vehicle["id"],))
    lock_cells(conn, [(r["lat"], r["lon"]) for r in reports])
    created = 0
    for rep in reports:
        detected_at = batch.started_at + timedelta(milliseconds=rep["centre_ms"])
        first_at = batch.started_at + timedelta(milliseconds=rep["first_ms"])
        merged_id = _merge_with_last_report(conn, vehicle["id"], rep, first_at, gap_s)
        if merged_id is not None:
            if conn.execute("SELECT filtered_reason FROM reports WHERE id = %s",
                            (merged_id,)).fetchone()["filtered_reason"] is None:
                attach_report(conn, merged_id)
            continue
        kmh = None if rep["speed_mps"] is None else rep["speed_mps"] * 3.6
        reason = _osm_reason(conn, rep["lat"], rep["lon"], filter_m)
        rid = conn.execute(
            "INSERT INTO reports (batch_id, vehicle_id, geom, detected_at, severity, severity_level, "
            "confidence, speed_kmh, speed_band, filtered_reason, simulated) VALUES "
            "(%(b)s, %(v)s, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography, %(at)s, %(s)s, "
            "%(lvl)s, %(c)s, %(kmh)s, %(band)s, %(reason)s, %(sim)s) RETURNING id",
            {"b": batch_id, "v": vehicle["id"], "lat": rep["lat"], "lon": rep["lon"], "at": detected_at,
             "s": rep["severity"], "lvl": severity_level(rep["severity"]), "c": rep["confidence"],
             "kmh": kmh, "band": speed_band(kmh), "reason": reason, "sim": vehicle["simulated"]},
        ).fetchone()["id"]
        created += 1
        if reason is None:  # filtered reports never join a pothole
            attach_report(conn, rid)
    return created


def process_batch(batch_id: int, batch) -> None:
    """Background task. Marks the batch processed (with counts) or failed (with the error)."""
    try:
        with connect() as conn:
            vehicle = conn.execute(
                "SELECT v.id, v.simulated FROM sensor_batches b JOIN trips t ON t.id = b.trip_id "
                "JOIN vehicles v ON v.id = t.vehicle_id WHERE b.id = %s", (batch_id,)).fetchone()
            min_conf = get_setting(conn, "min_confidence")
        window_count, pothole_windows, hits = analyse(batch, min_conf)
        with connect() as conn:  # ONE transaction for steps 5-11
            save_reports(conn, batch_id, batch, vehicle, hits)
            conn.execute(
                "UPDATE sensor_batches SET status = 'processed', window_count = %s, pothole_windows = %s, "
                "error = NULL WHERE id = %s", (window_count, pothole_windows, batch_id))
    except Exception as e:  # noqa: BLE001 - any error must end as a 'failed' batch, never 'received' forever
        log.exception("batch %s failed", batch_id)
        with connect() as conn:
            conn.execute("UPDATE sensor_batches SET status = 'failed', error = %s WHERE id = %s",
                         (f"{type(e).__name__}: {e}"[:500], batch_id))
