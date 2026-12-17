"""Inspector + admin + dashboard + notifications + settings APIs (phase 4)."""
from datetime import date, timedelta

import pytest

from tests.helpers import POTHOLE, batch_body

KM_PER_DEG_LAT = 111.32


@pytest.fixture
def people(make_user, auth_header):
    """admin, two inspectors and a driver, each with .h (auth header)."""
    out = {}
    for key, role in (("admin", "admin"), ("insp", "inspector"), ("insp2", "inspector"), ("driver", "driver")):
        u = make_user(role)
        out[key] = {**u, "h": auth_header(u)}
    return out


def _status(db, pid):
    return db.execute("SELECT status FROM potholes WHERE id = %s", (pid,)).fetchone()["status"]


def _notes(db, user_id, type_=None):
    q = "SELECT type, pothole_id, message FROM notifications WHERE user_id = %s"
    return db.execute(q + (" AND type = %s" if type_ else ""), (user_id, type_) if type_ else (user_id,)).fetchall()


# ---------- assign + queue ----------

def test_admin_assigns_inspector_who_gets_notification_and_sees_it_in_queue(client, people, make_pothole, db):
    pid = make_pothole("pending_inspection")
    r = client.patch(f"/potholes/{pid}/assign", headers=people["admin"]["h"], json={"inspector_id": people["insp"]["id"]})
    assert r.status_code == 200 and r.json()["assigned_inspector_id"] == people["insp"]["id"], r.text
    assert [n["pothole_id"] for n in _notes(db, people["insp"]["id"], "inspection_assigned")] == [pid], \
        "assigned inspector must get an inspection_assigned notification"
    q = client.get("/inspections/queue", headers=people["insp"]["h"])
    assert q.status_code == 200 and [p["id"] for p in q.json()] == [pid], f"queue should hold the pothole: {q.text}"
    q2 = client.get("/inspections/queue", headers=people["insp2"]["h"])
    assert q2.json() == [], "another inspector's queue must not show it"


def test_admin_queue_shows_all_pending(client, people, make_pothole):
    a = make_pothole("pending_inspection")
    b = make_pothole("reopened", assigned_to=people["insp"]["id"])
    make_pothole("detected")
    make_pothole("confirmed")
    q = client.get("/inspections/queue", headers=people["admin"]["h"])
    assert sorted(p["id"] for p in q.json()) == [a, b], f"admin queue = pending + reopened, got {q.json()}"


def test_assign_to_a_driver_returns_422(client, people, make_pothole):
    pid = make_pothole()
    r = client.patch(f"/potholes/{pid}/assign", headers=people["admin"]["h"], json={"inspector_id": people["driver"]["id"]})
    assert r.status_code == 422, f"only an active inspector can be assigned, got {r.status_code}"


def test_assign_a_detected_pothole_returns_409(client, people, make_pothole):
    pid = make_pothole("detected")
    r = client.patch(f"/potholes/{pid}/assign", headers=people["admin"]["h"], json={"inspector_id": people["insp"]["id"]})
    assert r.status_code == 409, f"a pothole below the threshold cannot be assigned, got {r.status_code}"


def test_inspector_cannot_assign(client, people, make_pothole):
    pid = make_pothole()
    r = client.patch(f"/potholes/{pid}/assign", headers=people["insp"]["h"], json={"inspector_id": people["insp"]["id"]})
    assert r.status_code == 403


# ---------- inspections ----------

def test_assigned_inspector_says_real_and_pothole_is_confirmed(client, people, make_pothole, db):
    pid = make_pothole(assigned_to=people["insp"]["id"])
    r = client.post(f"/potholes/{pid}/inspections", headers=people["insp"]["h"],
                    json={"verdict": "real", "observed_level": "high", "notes": "deep, 20 cm"})
    assert r.status_code == 201, r.text
    assert r.json()["pothole"]["status"] == "confirmed" and _status(db, pid) == "confirmed"
    assert r.json()["inspection"]["verdict"] == "real" and r.json()["inspection"]["observed_level"] == "high"
    assert [n["type"] for n in _notes(db, people["admin"]["id"])] == ["confirmed"], "admin is told"


def test_assigned_inspector_says_fake_and_pothole_is_rejected(client, people, make_pothole, db):
    pid = make_pothole("reopened", assigned_to=people["insp"]["id"])
    r = client.post(f"/potholes/{pid}/inspections", headers=people["insp"]["h"], json={"verdict": "fake"})
    assert r.status_code == 201 and _status(db, pid) == "rejected", r.text


def test_other_inspector_cannot_inspect(client, people, make_pothole, db):
    pid = make_pothole(assigned_to=people["insp"]["id"])
    r = client.post(f"/potholes/{pid}/inspections", headers=people["insp2"]["h"], json={"verdict": "real"})
    assert r.status_code == 403, f"only the assigned inspector (or admin), got {r.status_code}"
    assert _status(db, pid) == "pending_inspection"


def test_admin_can_inspect_without_assignment(client, people, make_pothole, db):
    pid = make_pothole()
    r = client.post(f"/potholes/{pid}/inspections", headers=people["admin"]["h"], json={"verdict": "real"})
    assert r.status_code == 201 and _status(db, pid) == "confirmed"


def test_inspecting_a_detected_pothole_returns_409_and_saves_nothing(client, people, make_pothole, db):
    pid = make_pothole("detected")
    r = client.post(f"/potholes/{pid}/inspections", headers=people["admin"]["h"], json={"verdict": "real"})
    assert r.status_code == 409 and r.json()["error"] == "cannot go from detected to confirmed", r.text
    assert db.execute("SELECT count(*) AS n FROM inspections").fetchone()["n"] == 0, "no inspection row on 409"
    assert db.execute("SELECT count(*) AS n FROM pothole_events").fetchone()["n"] == 0


def test_bad_verdict_returns_422(client, people, make_pothole):
    pid = make_pothole()
    r = client.post(f"/potholes/{pid}/inspections", headers=people["admin"]["h"], json={"verdict": "maybe"})
    assert r.status_code == 422


def test_driver_cannot_inspect(client, people, make_pothole):
    pid = make_pothole()
    r = client.post(f"/potholes/{pid}/inspections", headers=people["driver"]["h"], json={"verdict": "real"})
    assert r.status_code == 403


def test_inspect_unknown_pothole_returns_404(client, people):
    r = client.post("/potholes/9999/inspections", headers=people["admin"]["h"], json={"verdict": "real"})
    assert r.status_code == 404


# ---------- repair + fixed ----------

def test_admin_schedules_repair_then_inspector_marks_fixed(client, people, make_pothole, db):
    pid = make_pothole("confirmed", assigned_to=people["insp"]["id"])
    due = (date.today() + timedelta(days=7)).isoformat()
    r = client.patch(f"/potholes/{pid}/schedule-repair", headers=people["admin"]["h"], json={"repair_due_date": due})
    assert r.status_code == 200 and r.json()["status"] == "repair_scheduled" and r.json()["repair_due_date"] == due, r.text
    assert [n["type"] for n in _notes(db, people["insp"]["id"])] == ["repair_scheduled"], "inspector is told"
    f = client.patch(f"/potholes/{pid}/fixed", headers=people["insp"]["h"], json={"note": "patched"})
    assert f.status_code == 200 and f.json()["status"] == "fixed", f.text
    ev = db.execute("SELECT to_status, actor_id, note FROM pothole_events ORDER BY id").fetchall()
    assert ev[-1] == {"to_status": "fixed", "actor_id": people["insp"]["id"], "note": "patched"}, f"{ev}"


def test_schedule_repair_before_confirmation_returns_409(client, people, make_pothole):
    pid = make_pothole("pending_inspection")
    due = (date.today() + timedelta(days=7)).isoformat()
    r = client.patch(f"/potholes/{pid}/schedule-repair", headers=people["admin"]["h"], json={"repair_due_date": due})
    assert r.status_code == 409, f"pending -> repair_scheduled is not allowed, got {r.status_code}"


def test_schedule_repair_in_the_past_returns_422(client, people, make_pothole):
    pid = make_pothole("confirmed")
    r = client.patch(f"/potholes/{pid}/schedule-repair", headers=people["admin"]["h"],
                     json={"repair_due_date": (date.today() - timedelta(days=3)).isoformat()})
    assert r.status_code == 422


def test_other_inspector_cannot_mark_fixed(client, people, make_pothole):
    pid = make_pothole("repair_scheduled", assigned_to=people["insp"]["id"])
    r = client.patch(f"/potholes/{pid}/fixed", headers=people["insp2"]["h"], json={})
    assert r.status_code == 403


# ---------- potholes: nearby, list, detail, history ----------

def test_driver_nearby_shows_only_confirmed_and_repair_scheduled(client, people, make_pothole):
    shown = {make_pothole("confirmed"), make_pothole("repair_scheduled")}
    for s in ("detected", "pending_inspection", "rejected", "fixed", "reopened"):
        make_pothole(s)
    r = client.get("/potholes/nearby", headers=people["driver"]["h"], params={"lat": 12.0, "lon": 80.0})
    assert r.status_code == 200, r.text
    assert {p["id"] for p in r.json()} == shown, f"drivers see only confirmed + repair_scheduled, got {r.json()}"
    a = client.get("/potholes/nearby", headers=people["admin"]["h"], params={"lat": 12.0, "lon": 80.0})
    assert len(a.json()) == 7, "admin sees every status"


def test_nearby_respects_radius_and_sorts_by_distance(client, people, make_pothole):
    far = make_pothole("confirmed", lat=12.0 + 3 / KM_PER_DEG_LAT)
    near = make_pothole("confirmed", lat=12.0 + 1 / KM_PER_DEG_LAT)
    make_pothole("confirmed", lat=12.0 + 20 / KM_PER_DEG_LAT)
    r = client.get("/potholes/nearby", headers=people["driver"]["h"], params={"lat": 12.0, "lon": 80.0, "radius_km": 5})
    assert [p["id"] for p in r.json()] == [near, far], f"within 5 km, nearest first: {r.json()}"
    assert 900 < r.json()[0]["distance_m"] < 1100


def test_nearby_without_lat_returns_422(client, people):
    r = client.get("/potholes/nearby", headers=people["driver"]["h"], params={"lon": 80.0})
    assert r.status_code == 422


def test_list_potholes_filters_by_status_and_bbox(client, people, make_pothole):
    a = make_pothole("confirmed", lat=12.0, lon=80.0)
    make_pothole("detected", lat=12.0, lon=80.0)
    make_pothole("confirmed", lat=13.0, lon=81.0)
    r = client.get("/potholes", headers=people["insp"]["h"],
                   params={"status": "confirmed", "bbox": "79.9,11.9,80.1,12.1"})
    assert r.status_code == 200 and [p["id"] for p in r.json()] == [a], r.text
    both = client.get("/potholes", headers=people["admin"]["h"], params={"status": "confirmed,detected"})
    assert len(both.json()) == 3


def test_list_potholes_bad_bbox_returns_422(client, people):
    r = client.get("/potholes", headers=people["admin"]["h"], params={"bbox": "1,2,3"})
    assert r.status_code == 422


def test_driver_cannot_list_all_potholes(client, people):
    assert client.get("/potholes", headers=people["driver"]["h"]).status_code == 403


def test_pothole_detail_has_reports_inspections_events(client, people, make_pothole, db):
    # one real pass through the pipeline makes a pothole with a report
    vid = client.post("/vehicles", headers=people["driver"]["h"], json={"type": "car"}).json()["id"]
    tid = client.post("/trips", headers=people["driver"]["h"], json={"vehicle_id": vid}).json()["id"]
    client.post(f"/trips/{tid}/batches", headers=people["driver"]["h"], json=batch_body())
    pid = db.execute("SELECT id FROM potholes").fetchone()["id"]
    db.execute("UPDATE potholes SET status = 'pending_inspection' WHERE id = %s", (pid,))
    client.post(f"/potholes/{pid}/inspections", headers=people["admin"]["h"], json={"verdict": "real"})
    r = client.get(f"/potholes/{pid}", headers=people["insp"]["h"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "confirmed" and abs(d["lat"] - POTHOLE["lat"]) < 1e-6
    assert len(d["reports"]) == 1 and d["reports"][0]["speed_band"] == "slow", f"reports: {d['reports']}"
    assert d["inspections"][0]["verdict"] == "real" and d["inspections"][0]["inspector_name"]
    assert [e["to_status"] for e in d["events"]] == ["confirmed"]


def test_pothole_history_groups_by_day_and_speed_band(client, people, db):
    vid = client.post("/vehicles", headers=people["driver"]["h"], json={"type": "car"}).json()["id"]
    tid = client.post("/trips", headers=people["driver"]["h"], json={"vehicle_id": vid}).json()["id"]
    client.post(f"/trips/{tid}/batches", headers=people["driver"]["h"], json=batch_body())
    pid = db.execute("SELECT id FROM potholes").fetchone()["id"]
    r = client.get(f"/potholes/{pid}/history", headers=people["admin"]["h"])
    assert r.status_code == 200, r.text
    h = r.json()
    assert len(h) == 1 and h[0]["speed_band"] == "slow" and h[0]["reports"] == 1, f"history: {h}"
    assert abs(h[0]["avg_severity"] - POTHOLE["expected"]["severity"]) < 1e-3


def test_unknown_pothole_returns_404(client, people):
    assert client.get("/potholes/9999", headers=people["admin"]["h"]).status_code == 404


# ---------- dashboard ----------

def test_dashboard_counts_9km_away_but_not_11km(client, people, make_pothole):
    make_pothole("confirmed", lat=12.0 + 9 / KM_PER_DEG_LAT)
    make_pothole("confirmed", lat=12.0 + 11 / KM_PER_DEG_LAT)
    r = client.get("/dashboard/summary", headers=people["admin"]["h"], params={"lat": 12.0, "lon": 80.0, "radius_km": 10})
    assert r.status_code == 200, r.text
    assert r.json()["by_status"]["confirmed"] == 1, f"9 km in, 11 km out: {r.json()['by_status']}"


def test_dashboard_counts_per_status_and_pending(client, people, make_pothole):
    for s in ("pending_inspection", "pending_inspection", "reopened", "confirmed", "fixed", "detected"):
        make_pothole(s)
    d = client.get("/dashboard/summary", headers=people["insp"]["h"], params={"lat": 12.0, "lon": 80.0}).json()
    assert d["by_status"] == {"detected": 1, "pending_inspection": 2, "confirmed": 1, "rejected": 0,
                              "repair_scheduled": 0, "fixed": 1, "reopened": 1}, f"{d['by_status']}"
    assert d["pending_inspections"] == 3, "pending_inspection + reopened"
    assert d["total"] == 6


def test_dashboard_detections_today_and_vehicles_and_level(client, people, db):
    vid = client.post("/vehicles", headers=people["driver"]["h"], json={"type": "car"}).json()["id"]
    tid = client.post("/trips", headers=people["driver"]["h"], json={"vehicle_id": vid}).json()["id"]
    from datetime import datetime, timezone
    client.post(f"/trips/{tid}/batches", headers=people["driver"]["h"],
                json=batch_body(started_at=datetime.now(timezone.utc)))
    d = client.get("/dashboard/summary", headers=people["admin"]["h"],
                   params={"lat": POTHOLE["lat"], "lon": POTHOLE["lon"]}).json()
    assert d["detections_today"] == 1 and d["filtered_today"] == 0 and d["vehicles_affected"] == 1, f"{d}"
    assert d["by_level"] == {"low": 1, "medium": 0, "high": 0}, f"{d['by_level']}"


def test_dashboard_average_days_to_fix(client, people, make_pothole, db):
    pid = make_pothole("fixed")
    db.execute("INSERT INTO pothole_events (pothole_id, from_status, to_status, created_at) VALUES "
               "(%s, 'detected', 'pending_inspection', now() - interval '10 days'), "
               "(%s, 'repair_scheduled', 'fixed', now() - interval '6 days')", (pid, pid))
    d = client.get("/dashboard/summary", headers=people["admin"]["h"], params={"lat": 12.0, "lon": 80.0}).json()
    assert abs(d["avg_days_to_fix"] - 4.0) < 0.01, f"pending -> fixed took 4 days, got {d['avg_days_to_fix']}"


def test_driver_cannot_see_dashboard(client, people):
    r = client.get("/dashboard/summary", headers=people["driver"]["h"], params={"lat": 12.0, "lon": 80.0})
    assert r.status_code == 403


# ---------- notifications ----------

def test_reading_a_notification_lowers_unread_count(client, people, make_pothole):
    pid = make_pothole()
    for _ in range(2):
        client.patch(f"/potholes/{pid}/assign", headers=people["admin"]["h"], json={"inspector_id": people["insp"]["id"]})
    n = client.get("/notifications", headers=people["insp"]["h"]).json()
    assert n["unread_count"] == 2 and len(n["items"]) == 2, f"{n}"
    r = client.patch(f"/notifications/{n['items'][0]['id']}/read", headers=people["insp"]["h"])
    assert r.status_code == 200 and r.json()["read_at"], r.text
    after = client.get("/notifications", headers=people["insp"]["h"]).json()
    assert after["unread_count"] == 1, f"unread count should drop to 1, got {after['unread_count']}"
    only_unread = client.get("/notifications", headers=people["insp"]["h"], params={"unread_only": True}).json()
    assert len(only_unread["items"]) == 1


def test_user_cannot_read_another_users_notification(client, people, make_pothole):
    pid = make_pothole()
    client.patch(f"/potholes/{pid}/assign", headers=people["admin"]["h"], json={"inspector_id": people["insp"]["id"]})
    nid = client.get("/notifications", headers=people["insp"]["h"]).json()["items"][0]["id"]
    r = client.patch(f"/notifications/{nid}/read", headers=people["insp2"]["h"])
    assert r.status_code == 404, f"someone else's notification should be 404, got {r.status_code}"


# ---------- settings ----------

def test_admin_reads_and_changes_a_setting(client, people):
    s = client.get("/admin/settings", headers=people["admin"]["h"])
    assert s.status_code == 200 and {x["key"]: x["value"] for x in s.json()}["vehicle_threshold"] == "3"
    r = client.put("/admin/settings/vehicle_threshold", headers=people["admin"]["h"], json={"value": "5"})
    assert r.status_code == 200 and r.json()["value"] == "5", r.text


@pytest.mark.parametrize("key,value", [("vehicle_threshold", "0"), ("vehicle_threshold", "abc"),
                                       ("cluster_radius_m", "500"), ("min_confidence", "1.5")])
def test_bad_setting_value_returns_422(client, people, key, value):
    r = client.put(f"/admin/settings/{key}", headers=people["admin"]["h"], json={"value": value})
    assert r.status_code == 422, f"{key}={value} should be rejected, got {r.status_code}"


def test_unknown_setting_returns_404(client, people):
    r = client.put("/admin/settings/nope", headers=people["admin"]["h"], json={"value": "1"})
    assert r.status_code == 404


def test_inspector_cannot_change_settings(client, people):
    r = client.put("/admin/settings/vehicle_threshold", headers=people["insp"]["h"], json={"value": "5"})
    assert r.status_code == 403
