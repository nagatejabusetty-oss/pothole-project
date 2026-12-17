"""Demo data. Safe to run twice (the second run adds nothing).

    python -m scripts.seed --password <demo password>        (or env SEED_PASSWORD)

Makes: admin@demo.in, inspector@demo.in, driver1-3@demo.in (all with that password), demo OSM points,
and 6 weeks of SIMULATED history for 5 potholes on approximate points near NH48 (Sriperumbudur, Chennai):
  growing (pending_inspection, severity grows low -> high), confirmed, repair_scheduled, fixed, detected,
  plus one detection today next to a demo speed bump (filtered).
Every seeded vehicle / trip / report has simulated = true. Severity growth over weeks is SIMULATED.
History goes through the real clustering + status code (services/cluster.py, services/status.py).
"""
import argparse
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.auth import hash_password
from app.model import severity_level
from app.services.cluster import attach_report
from app.services.status import change_status
from scripts import load_osm

DEMO_OSM = Path(__file__).resolve().parents[1] / "data/osm_demo.geojson"
SPEED_KMH = 45  # every seeded pass in the "mid" band, so growth compares like with like
# approximate points along NH48 near Sriperumbudur (demo only), (lat, lon)
SPOTS = {"growing": (12.9530, 80.0150), "confirmed": (12.9505, 79.9950), "repair": (12.9480, 79.9750),
         "fixed": (12.9460, 79.9580), "detected": (12.9425, 79.9350)}
BUMP = (12.9440, 79.9450)  # demo speed bump (data/osm_demo.geojson)


def _user(conn, email, name, role, password) -> int:
    conn.execute("INSERT INTO users (email, password_hash, name, role) VALUES (%s, %s, %s, %s) "
                 "ON CONFLICT (email) DO NOTHING", (email, hash_password(password), name, role))
    return conn.execute("SELECT id FROM users WHERE email = %s", (email,)).fetchone()["id"]


def _pass(conn, vehicle_id, at, lat, lon, severity, filtered=None) -> None:
    """One simulated trip with one processed batch and one report (then the real clustering)."""
    trip = conn.execute("INSERT INTO trips (vehicle_id, status, started_at, ended_at, simulated) "
                        "VALUES (%s, 'ended', %s, %s, true) RETURNING id",
                        (vehicle_id, at, at + timedelta(minutes=2))).fetchone()["id"]
    batch = conn.execute(
        "INSERT INTO sensor_batches (trip_id, seq, started_at, ended_at, raw_rate_hz, sample_count, window_count, "
        "pothole_windows, status) VALUES (%s, 1, %s, %s, 100, 12001, 473, 3, 'processed') RETURNING id",
        (trip, at, at + timedelta(minutes=2))).fetchone()["id"]
    rid = conn.execute(
        "INSERT INTO reports (batch_id, vehicle_id, geom, detected_at, severity, severity_level, confidence, "
        "speed_kmh, speed_band, filtered_reason, simulated) VALUES "
        "(%s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s, %s, %s, 0.9, %s, 'mid', %s, true) "
        "RETURNING id", (batch, vehicle_id, lon, lat, at, severity, severity_level(severity), SPEED_KMH,
                         filtered)).fetchone()["id"]
    if filtered is None:
        attach_report(conn, rid)


def _pothole_at(conn, lat, lon) -> int:
    return conn.execute("SELECT id FROM potholes ORDER BY geom <-> ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography "
                        "LIMIT 1", (lon, lat)).fetchone()["id"]


def _inspect_real(conn, pid, inspector_id) -> None:
    conn.execute("UPDATE potholes SET assigned_inspector_id = %s WHERE id = %s", (inspector_id, pid))
    change_status(conn, pid, "confirmed", inspector_id, "inspection: real")
    conn.execute("INSERT INTO inspections (pothole_id, inspector_id, verdict, observed_level, notes) "
                 "VALUES (%s, %s, 'real', 'medium', 'seed: simulated inspection')", (pid, inspector_id))


def seed(db_url: str | None = None, password: str | None = None) -> None:
    if not password or len(password) < 8:
        raise SystemExit("give a demo password (8+ chars): --password or env SEED_PASSWORD")
    if db_url is None:
        from app.config import settings
        db_url = settings.database_url
    now = datetime.now(timezone.utc)
    with psycopg.connect(db_url, row_factory=dict_row) as conn:  # ONE transaction: all or nothing
        admin = _user(conn, "admin@demo.in", "Demo Admin", "admin", password)
        insp = _user(conn, "inspector@demo.in", "Demo Inspector", "inspector", password)
        drivers = [_user(conn, f"driver{i}@demo.in", f"Demo Driver {i}", "driver", password) for i in (1, 2, 3)]
        osm = load_osm.load(conn, DEMO_OSM)
        if conn.execute("SELECT 1 FROM vehicles WHERE label LIKE %s LIMIT 1", ("SEED-%",)).fetchone():
            print(f"users ok, {osm} new OSM points; history already seeded: skipped")
            return
        vehicles = [conn.execute("INSERT INTO vehicles (owner_id, type, label, simulated) VALUES (%s, %s, %s, true) "
                                 "RETURNING id", (drivers[i % 3], t, f"SEED-{i + 1}")).fetchone()["id"]
                    for i, t in enumerate(["car", "bike", "truck", "bus", "auto"])]

        def weeks(spot, n_vehicles, sev, n_weeks=6, last_days_ago=1):
            lat, lon = SPOTS[spot]
            for w in range(n_weeks):
                for i in range(n_vehicles):
                    at = now - timedelta(days=7 * (n_weeks - 1 - w) + last_days_ago, hours=3 * i)
                    _pass(conn, vehicles[i], at, lat, lon, sev(w, i))
            return _pothole_at(conn, lat, lon)

        weeks("growing", 3, lambda w, i: 1.5 + 0.4 * w + 0.05 * i)          # low -> high over 6 weeks
        confirmed = weeks("confirmed", 3, lambda w, i: 2.6, n_weeks=2)
        _inspect_real(conn, confirmed, insp)
        repair = weeks("repair", 4, lambda w, i: 3.0, n_weeks=3)
        _inspect_real(conn, repair, insp)
        conn.execute("UPDATE potholes SET repair_due_date = %s WHERE id = %s", (date.today() + timedelta(days=5), repair))
        change_status(conn, repair, "repair_scheduled", admin, "seed")
        fixed = weeks("fixed", 3, lambda w, i: 2.2, n_weeks=3, last_days_ago=21)
        _inspect_real(conn, fixed, insp)
        change_status(conn, fixed, "repair_scheduled", admin, "seed")
        change_status(conn, fixed, "fixed", insp, "seed: patched")
        for to, days in (("pending_inspection", 20), ("confirmed", 18), ("repair_scheduled", 15), ("fixed", 6)):
            conn.execute("UPDATE pothole_events SET created_at = now() - make_interval(days => %s) "
                         "WHERE pothole_id = %s AND to_status = %s", (days, fixed, to))
        conn.execute("UPDATE potholes SET status_changed_at = now() - interval '6 days' WHERE id = %s", (fixed,))
        weeks("detected", 1, lambda w, i: 1.8, n_weeks=2)
        _pass(conn, vehicles[0], now - timedelta(hours=1), BUMP[0] + 0.00005, BUMP[1], 2.4, filtered="near_speed_bump")
        n = conn.execute("SELECT count(*) AS n FROM potholes").fetchone()["n"]
        print(f"seeded: 5 users, {osm} OSM points, {len(vehicles)} vehicles, {n} potholes (history is SIMULATED)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--password", default=os.environ.get("SEED_PASSWORD"))
    seed(password=ap.parse_args().password)
