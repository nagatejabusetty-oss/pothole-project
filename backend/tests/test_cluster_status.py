"""Clustering, threshold, status moves, notifications, growth, concurrency (steps 7-11)."""
import threading
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from tests.helpers import POTHOLE, batch_body

LAT, LON = POTHOLE["lat"], POTHOLE["lon"]
M_PER_DEG_LAT = 111_320
STATUSES = ["detected", "pending_inspection", "confirmed", "rejected", "repair_scheduled", "fixed", "reopened"]
ALLOWED = {  # docs/DB_SCHEMA.md status flow
    ("detected", "pending_inspection"), ("pending_inspection", "confirmed"), ("pending_inspection", "rejected"),
    ("reopened", "confirmed"), ("reopened", "rejected"), ("confirmed", "repair_scheduled"),
    ("repair_scheduled", "fixed"), ("fixed", "reopened"), ("rejected", "reopened"),
}


def now():
    return datetime.now(timezone.utc)


@pytest.fixture
def drive(client, make_user, auth_header):
    """drive(lat, lon, at=None, driver=None) -> driver used. One NEW vehicle (unless driver given) passes
    over the fixture pothole at (lat, lon)."""
    def _drive(lat=LAT, lon=LON, at=None, driver=None, seq=1):
        if driver is None:
            u = make_user("driver")
            h = auth_header(u)
            vid = client.post("/vehicles", headers=h, json={"type": "car"}).json()["id"]
            driver = {"h": h, "vehicle_id": vid}
        trip = client.post("/trips", headers=driver["h"], json={"vehicle_id": driver["vehicle_id"]}).json()
        r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"],
                        json=batch_body(seq=seq, started_at=at or now(), lat=lat, lon=lon))
        assert r.status_code == 202, r.text
        return driver
    return _drive


def potholes(db):
    return db.execute("SELECT * FROM potholes ORDER BY id").fetchall()


def notes(db, type_=None):
    q = "SELECT user_id, pothole_id, type, message FROM notifications"
    return db.execute(q + (" WHERE type = %s" if type_ else "") + " ORDER BY id",
                      (type_,) if type_ else None).fetchall()


# ---------- clustering ----------

def test_two_reports_10m_apart_join_the_same_pothole(drive, db):
    drive()
    drive(lat=LAT + 10 / M_PER_DEG_LAT)
    ps = potholes(db)
    assert len(ps) == 1, f"reports 10 m apart should be ONE pothole, got {len(ps)}"
    assert ps[0]["report_count"] == 2 and ps[0]["vehicle_count"] == 2, f"stats wrong: {ps[0]}"


def test_two_reports_30m_apart_make_two_potholes(drive, db):
    drive()
    drive(lat=LAT + 30 / M_PER_DEG_LAT)
    assert len(potholes(db)) == 2, "reports 30 m apart (> cluster_radius_m 15) should be 2 potholes"


def test_new_pothole_starts_as_detected_with_stats(drive, db):
    drive()
    p = potholes(db)[0]
    assert p["status"] == "detected", f"first report -> detected, got {p['status']}"
    assert abs(p["max_severity"] - POTHOLE["expected"]["severity"]) < 1e-3 and p["severity_level"] == "low"
    linked = db.execute("SELECT count(*) AS n FROM reports WHERE pothole_id = %s", (p["id"],)).fetchone()["n"]
    assert linked == 1, "the report must point to its pothole"


# ---------- threshold ----------

def test_three_different_vehicles_send_pothole_to_inspection_and_notify_every_admin(drive, db, make_user):
    admins = [make_user("admin"), make_user("admin")]
    make_user("inspector")
    for _ in range(3):
        drive()
    p = potholes(db)[0]
    assert p["status"] == "pending_inspection", f"3 vehicles should send it to inspection, got {p['status']}"
    got = sorted(n["user_id"] for n in notes(db, "threshold_reached"))
    assert got == sorted(a["id"] for a in admins), f"each admin (only admins) gets ONE notification, got {got}"
    ev = db.execute("SELECT from_status, to_status, actor_id FROM pothole_events").fetchall()
    assert ev == [{"from_status": "detected", "to_status": "pending_inspection", "actor_id": None}], f"{ev}"


def test_same_vehicle_three_times_does_not_reach_threshold(drive, db):
    d = drive(at=now())
    drive(driver=d, at=now() + timedelta(minutes=10))
    drive(driver=d, at=now() + timedelta(minutes=20))
    p = potholes(db)[0]
    assert p["status"] == "detected", f"ONE vehicle three times must stay detected, got {p['status']}"
    assert p["report_count"] == 3 and p["vehicle_count"] == 1, f"stats wrong: {p}"


def test_threshold_changed_to_5_three_vehicles_stay_detected(drive, db):
    db.execute("UPDATE settings SET value = '5' WHERE key = 'vehicle_threshold'")
    for _ in range(3):
        drive()
    assert potholes(db)[0]["status"] == "detected", "threshold 5: 3 vehicles are not enough"


def test_filtered_report_does_not_count_towards_threshold(drive, db):
    for _ in range(2):
        drive()
    db.execute("INSERT INTO osm_features (osm_id, type, geom) VALUES "
               "(9, 'speed_bump', ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)", (LON, LAT))
    drive()
    p = potholes(db)[0]
    assert p["status"] == "detected" and p["vehicle_count"] == 2, f"filtered report must not count: {p}"


# ---------- status moves ----------

def _pothole_with_status(db, status):
    return db.execute(
        "INSERT INTO potholes (geom, status) VALUES (ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s) "
        "RETURNING id", (LON, LAT, status)).fetchone()["id"]


@pytest.mark.parametrize("frm,to", [(a, b) for a in STATUSES for b in STATUSES])
def test_status_move(frm, to, db, test_db):
    from app.services.status import StatusError, change_status

    pid = _pothole_with_status(db, frm)
    with psycopg.connect(test_db, row_factory=psycopg.rows.dict_row) as conn:
        if (frm, to) in ALLOWED:
            change_status(conn, pid, to, actor_id=None, note="test")
        else:
            with pytest.raises(StatusError, match=f"cannot go from {frm} to {to}"):
                change_status(conn, pid, to, actor_id=None, note="test")
    status = db.execute("SELECT status FROM potholes WHERE id = %s", (pid,)).fetchone()["status"]
    events = db.execute("SELECT from_status, to_status FROM pothole_events WHERE pothole_id = %s", (pid,)).fetchall()
    if (frm, to) in ALLOWED:
        assert status == to, f"{frm} -> {to} is allowed, status is {status}"
        assert events == [{"from_status": frm, "to_status": to}], f"exactly one event row expected, got {events}"
    else:
        assert status == frm, f"{frm} -> {to} is NOT allowed, status changed to {status}"
        assert events == [], f"a blocked move must not write an event, got {events}"


# ---------- reopen ----------

def _mark_fixed(db, pid):
    db.execute("UPDATE potholes SET status = 'fixed', status_changed_at = now() WHERE id = %s", (pid,))


def test_fixed_pothole_and_three_new_vehicles_after_fix_is_reopened(drive, db, make_user):
    admin = make_user("admin")
    for _ in range(3):
        drive(at=now() - timedelta(days=1))
    pid = potholes(db)[0]["id"]
    _mark_fixed(db, pid)
    for _ in range(3):
        drive(at=now() + timedelta(seconds=5))
    p = potholes(db)[0]
    assert p["status"] == "reopened", f"3 new vehicles after the fix should reopen it, got {p['status']}"
    got = notes(db, "reopened")
    assert [n["user_id"] for n in got] == [admin["id"]], "admin gets a 'reopened' notification"
    assert "by 3 vehicles" in got[0]["message"], f"count only vehicles AFTER the fix (3, not 6): {got[0]['message']}"


def test_fixed_pothole_with_two_new_vehicles_stays_fixed(drive, db):
    for _ in range(3):
        drive(at=now() - timedelta(days=1))
    pid = potholes(db)[0]["id"]
    _mark_fixed(db, pid)
    for _ in range(2):
        drive(at=now() + timedelta(seconds=5))
    assert potholes(db)[0]["status"] == "fixed", "old reports (before the fix) must not count again"


# ---------- severity growth ----------

def _add_report(db, pid, vehicle_id, batch_id, severity, at, band="slow"):
    db.execute(
        "INSERT INTO reports (batch_id, vehicle_id, pothole_id, geom, detected_at, severity, severity_level, "
        "confidence, speed_kmh, speed_band) VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, "
        "%s, %s, 'low', 0.9, 18, %s)", (batch_id, vehicle_id, pid, LON, LAT, at, severity, band))


def _ids(db):
    r = db.execute("SELECT r.pothole_id, r.vehicle_id, r.batch_id FROM reports r LIMIT 1").fetchone()
    return r["pothole_id"], r["vehicle_id"], r["batch_id"]


def test_severity_grew_one_level_in_same_speed_band_notifies_admins(drive, db, make_user):
    admin = make_user("admin")
    d = drive(at=now())
    pid, vid, bid = _ids(db)
    for days in (10, 12):
        _add_report(db, pid, vid, bid, 0.5, now() - timedelta(days=days))   # before: low
    _add_report(db, pid, vid, bid, 3.0, now() - timedelta(days=1))           # recent: with fixture -> medium
    drive(driver=d, at=now() + timedelta(minutes=10))
    got = notes(db, "severity_grew")
    assert [n["user_id"] for n in got] == [admin["id"]], f"admin should get severity_grew, got {got}"
    assert "slow" in got[0]["message"], f"message should name the speed band: {got[0]['message']}"


def test_severity_in_a_different_speed_band_is_not_growth(drive, db, make_user):
    make_user("admin")
    d = drive(at=now())
    pid, vid, bid = _ids(db)
    for days in (10, 12):
        _add_report(db, pid, vid, bid, 0.5, now() - timedelta(days=days), band="fast")
    _add_report(db, pid, vid, bid, 3.0, now() - timedelta(days=1))
    drive(driver=d, at=now() + timedelta(minutes=10))
    assert notes(db, "severity_grew") == [], "old reports in another speed band must not be compared"


# ---------- concurrency ----------

def test_batches_processed_at_the_same_time_for_the_same_spot_make_one_pothole(db, make_user):
    """4 vehicles' batches processed in parallel threads (own DB connections). The grid-cell lock must
    make them join ONE pothole."""
    from app.schemas import BatchIn
    from app.services.ingest import process_batch

    n = 4
    batch_ids, body = [], BatchIn.model_validate(batch_body(started_at=now()))
    for _ in range(n):
        u = make_user("driver")
        vid = db.execute("INSERT INTO vehicles (owner_id, type) VALUES (%s, 'car') RETURNING id", (u["id"],)).fetchone()["id"]
        tid = db.execute("INSERT INTO trips (vehicle_id) VALUES (%s) RETURNING id", (vid,)).fetchone()["id"]
        batch_ids.append(db.execute(
            "INSERT INTO sensor_batches (trip_id, seq, started_at, ended_at) VALUES (%s, 1, now(), now()) "
            "RETURNING id", (tid,)).fetchone()["id"])
    gate = threading.Barrier(n)

    def run(bid):
        gate.wait()
        process_batch(bid, body)

    threads = [threading.Thread(target=run, args=(b,)) for b in batch_ids]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    st = db.execute("SELECT status, error FROM sensor_batches ORDER BY id").fetchall()
    assert all(s["status"] == "processed" for s in st), f"every batch should be processed: {st}"
    ps = potholes(db)
    assert len(ps) == 1, f"parallel batches at one spot must make ONE pothole, got {len(ps)}"
    assert ps[0]["vehicle_count"] == n, f"all {n} vehicles counted, got {ps[0]['vehicle_count']}"
