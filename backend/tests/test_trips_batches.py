"""Vehicles, trips, batch upload and the model pipeline (steps 1-6)."""
import json

import pytest

from tests.helpers import NORMAL, POTHOLE, T0, batch_body, gzip_json


@pytest.fixture
def driver(make_user, auth_header):
    u = make_user("driver")
    return {**u, "h": auth_header(u)}


@pytest.fixture
def make_trip(client):
    def _make(driver, simulated=False):
        v = client.post("/vehicles", headers=driver["h"], json={"type": "car", "label": "KA01", "simulated": simulated})
        assert v.status_code == 201, v.text
        t = client.post("/trips", headers=driver["h"], json={"vehicle_id": v.json()["id"]})
        assert t.status_code == 201, t.text
        return t.json()
    return _make


def _reports(db):
    return db.execute(
        "SELECT id, vehicle_id, pothole_id, ST_Y(geom::geometry) AS lat, ST_X(geom::geometry) AS lon, "
        "severity, severity_level, confidence, speed_kmh, speed_band, filtered_reason, detected_at "
        "FROM reports ORDER BY id").fetchall()


def _batch_row(db, batch_id):
    return db.execute("SELECT status, error, window_count, pothole_windows, sample_count FROM sensor_batches "
                      "WHERE id = %s", (batch_id,)).fetchone()


# ---------- vehicles + trips ----------

def test_driver_adds_and_lists_own_vehicles(client, driver, make_user, auth_header):
    client.post("/vehicles", headers=driver["h"], json={"type": "bike"})
    other = make_user("driver")
    client.post("/vehicles", headers=auth_header(other), json={"type": "car"})
    r = client.get("/vehicles/me", headers=driver["h"])
    assert r.status_code == 200 and [v["type"] for v in r.json()] == ["bike"], f"only my vehicles: {r.json()}"


def test_bad_vehicle_type_returns_422(client, driver):
    r = client.post("/vehicles", headers=driver["h"], json={"type": "plane"})
    assert r.status_code == 422, f"unknown vehicle type should be 422, got {r.status_code}"


def test_trip_on_another_drivers_vehicle_returns_404(client, driver, make_user, auth_header):
    other = make_user("driver")
    v = client.post("/vehicles", headers=auth_header(other), json={"type": "car"}).json()
    r = client.post("/trips", headers=driver["h"], json={"vehicle_id": v["id"]})
    assert r.status_code == 404, f"someone else's vehicle should be 404, got {r.status_code}"


def test_start_and_end_trip(client, driver, make_trip):
    trip = make_trip(driver)
    assert trip["status"] == "active"
    r = client.post(f"/trips/{trip['id']}/end", headers=driver["h"])
    assert r.status_code == 200 and r.json()["status"] == "ended" and r.json()["ended_at"], r.text
    again = client.post(f"/trips/{trip['id']}/end", headers=driver["h"])
    assert again.status_code == 409, f"ending an ended trip should be 409, got {again.status_code}"


def test_inspector_cannot_start_trip(client, make_user, auth_header):
    r = client.post("/trips", headers=auth_header(make_user("inspector")), json={"vehicle_id": 1})
    assert r.status_code == 403, f"only drivers start trips, got {r.status_code}"


# ---------- batch upload checks ----------

def test_batch_with_arrays_of_different_length_returns_422(client, driver, make_trip):
    trip = make_trip(driver)
    body = batch_body()
    body["samples"]["az"] = body["samples"]["az"][:-5]
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=body)
    assert r.status_code == 422, f"arrays of different length should be 422, got {r.status_code}: {r.text}"
    assert "error" in r.json()


def test_batch_longer_than_150s_returns_422(client, driver, make_trip):
    trip = make_trip(driver)
    body = batch_body()
    body["samples"]["t"][-1] = 151_000
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=body)
    assert r.status_code == 422, f"batch over 150 s should be 422, got {r.status_code}"


def test_batch_with_time_going_backwards_returns_422(client, driver, make_trip):
    trip = make_trip(driver)
    body = batch_body()
    body["samples"]["t"][10] = 0
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=body)
    assert r.status_code == 422, f"t must always increase, got {r.status_code}"


def test_batch_body_too_big_is_rejected(client, driver, make_trip):
    trip = make_trip(driver)
    big = json.dumps(batch_body()) + " " * (5 * 1024 * 1024)
    r = client.post(f"/trips/{trip['id']}/batches", headers={**driver["h"], "Content-Type": "application/json"},
                    content=big)
    assert r.status_code == 413, f"body over 5 MB should be 413, got {r.status_code}"


def test_gzip_batch_is_accepted(client, driver, make_trip, db):
    trip = make_trip(driver)
    r = client.post(f"/trips/{trip['id']}/batches", content=gzip_json(batch_body()),
                    headers={**driver["h"], "Content-Type": "application/json", "Content-Encoding": "gzip"})
    assert r.status_code == 202, f"gzip body should be accepted, got {r.status_code}: {r.text}"
    assert _batch_row(db, r.json()["batch_id"])["status"] == "processed"


def test_driver_cannot_upload_to_another_drivers_trip(client, driver, make_trip, make_user, auth_header):
    other = make_user("driver")
    trip = make_trip({**other, "h": auth_header(other)})
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    assert r.status_code == 404, f"another driver's trip should be 404 (not 403), got {r.status_code}"


def test_upload_to_ended_trip_returns_409(client, driver, make_trip):
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/end", headers=driver["h"])
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    assert r.status_code == 409, f"upload to an ended trip should be 409, got {r.status_code}"


def test_same_trip_and_seq_twice_is_processed_once(client, driver, make_trip, db):
    trip = make_trip(driver)
    first = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(seq=7))
    second = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(seq=7))
    assert first.status_code == 202 and second.status_code == 202, f"{first.text} / {second.text}"
    assert second.json()["batch_id"] == first.json()["batch_id"], "a retry must return the FIRST batch id"
    assert second.json()["seq"] == 7
    n_batches = db.execute("SELECT count(*) AS n FROM sensor_batches").fetchone()["n"]
    assert n_batches == 1 and len(_reports(db)) == 1, f"retry must not double count: {n_batches} batches"


# ---------- pipeline ----------

def test_fixture_pothole_batch_makes_one_report_with_gps_position(client, driver, make_trip, db):
    trip = make_trip(driver)
    body = batch_body(gps=[{"t": 0, "lat": 12.0, "lon": 80.0, "speed_mps": 5.0},
                           {"t": 1990, "lat": 12.0002, "lon": 80.0, "speed_mps": 5.0}])
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=body)
    assert r.status_code == 202 and r.json()["status"] == "received", r.text
    batch = _batch_row(db, r.json()["batch_id"])
    assert batch["status"] == "processed", f"batch should be processed, got {batch}"
    assert batch["window_count"] == 1 and batch["pothole_windows"] == 1, f"counts wrong: {batch}"
    reps = _reports(db)
    assert len(reps) == 1, f"one pothole window -> one report, got {len(reps)}"
    rep = reps[0]
    assert abs(rep["lat"] - 12.0001) < 1e-6 and abs(rep["lon"] - 80.0) < 1e-9, \
        f"position should be GPS at the window centre (12.0001, 80.0), got {(rep['lat'], rep['lon'])}"
    assert abs(rep["severity"] - POTHOLE["expected"]["severity"]) < 1e-3, f"severity from the model: {rep}"
    assert rep["speed_band"] == "slow" and abs(rep["speed_kmh"] - 18.0) < 1e-3, f"5 m/s = 18 km/h: {rep}"
    assert rep["filtered_reason"] is None and rep["pothole_id"] is not None, "unfiltered report joins a pothole"


def test_normal_window_makes_no_report(client, driver, make_trip, db):
    trip = make_trip(driver)
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(windows=(NORMAL,)))
    assert _batch_row(db, r.json()["batch_id"])["status"] == "processed"
    assert _reports(db) == [], "a normal-road window must not make a report"


def test_pothole_windows_split_over_two_batches_make_one_report(client, driver, make_trip, db):
    """Batch edge: the same pass over a pothole lands in two batches 1.5 s apart -> ONE report."""
    from datetime import timedelta
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(seq=1))
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"],
                json=batch_body(seq=2, started_at=T0 + timedelta(milliseconds=1500)))
    assert len(_reports(db)) == 1, f"same pass, 1.5 s apart, same spot -> ONE report, got {len(_reports(db))}"


def test_pothole_seen_again_later_makes_a_second_report(client, driver, make_trip, db):
    from datetime import timedelta
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(seq=1))
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"],
                json=batch_body(seq=2, started_at=T0 + timedelta(minutes=10)))
    assert len(_reports(db)) == 2, "a pass 10 minutes later is a new report"


def test_pothole_next_to_osm_speed_bump_is_filtered(client, driver, make_trip, db):
    lat, lon = POTHOLE["lat"], POTHOLE["lon"]
    # bump about 11 m north (0.0001 deg lat), inside filter_radius_m = 25
    db.execute("INSERT INTO osm_features (osm_id, type, geom) VALUES "
               "(1, 'speed_bump', ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)", (lon, lat + 0.0001))
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    reps = _reports(db)
    assert len(reps) == 1 and reps[0]["filtered_reason"] == "near_speed_bump", f"should be filtered: {reps}"
    assert reps[0]["pothole_id"] is None, "a filtered report never joins a pothole"


def test_pothole_40m_from_speed_bump_is_not_filtered(client, driver, make_trip, db):
    lat, lon = POTHOLE["lat"], POTHOLE["lon"]
    db.execute("INSERT INTO osm_features (osm_id, type, geom) VALUES "
               "(1, 'speed_bump', ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)", (lon, lat + 0.00036))
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    assert _reports(db)[0]["filtered_reason"] is None, "40 m away is outside the 25 m filter"


def test_pothole_next_to_toll_gate_is_filtered_as_toll(client, driver, make_trip, db):
    lat, lon = POTHOLE["lat"], POTHOLE["lon"]
    db.execute("INSERT INTO osm_features (osm_id, type, geom) VALUES "
               "(2, 'toll_gate', ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)", (lon, lat))
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    assert _reports(db)[0]["filtered_reason"] == "near_toll"


def test_no_gps_fix_drops_window_but_batch_is_processed(client, driver, make_trip, db):
    trip = make_trip(driver)
    r = client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(gps=None))
    batch = _batch_row(db, r.json()["batch_id"])
    assert batch["status"] == "processed", f"no GPS is not an error, got {batch}"
    assert _reports(db) == [], "a window without a position must be dropped"


def test_simulated_vehicle_makes_simulated_report(client, driver, make_trip, db):
    trip = make_trip(driver, simulated=True)
    assert trip["simulated"] is True
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body())
    assert db.execute("SELECT simulated FROM reports").fetchone()["simulated"] is True


def test_list_batches_of_my_trip(client, driver, make_trip, make_user, auth_header):
    trip = make_trip(driver)
    client.post(f"/trips/{trip['id']}/batches", headers=driver["h"], json=batch_body(seq=1))
    r = client.get(f"/trips/{trip['id']}/batches", headers=driver["h"])
    assert r.status_code == 200 and r.json()[0]["seq"] == 1 and r.json()[0]["status"] == "processed", r.text
    admin = auth_header(make_user("admin"))
    assert client.get(f"/trips/{trip['id']}/batches", headers=admin).status_code == 200, "admin sees any trip"
    other = make_user("driver")
    assert client.get(f"/trips/{trip['id']}/batches", headers=auth_header(other)).status_code == 404


# ---------- /predict (admin test tool) ----------

def test_admin_predict_returns_pothole_for_fixture(client, make_user, auth_header):
    r = client.post("/predict", headers=auth_header(make_user("admin")),
                    json={"samples": POTHOLE["samples"], "lat": 1.5, "lon": 2.5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["label"] == "pothole" and body["lat"] == 1.5 and body["lon"] == 2.5, f"got {body}"
    assert set(body) == {"label", "confidence", "severity", "lat", "lon"}


def test_predict_bad_window_returns_422(client, make_user, auth_header):
    r = client.post("/predict", headers=auth_header(make_user("admin")), json={"samples": {"ax": [0.0] * 10}})
    assert r.status_code == 422 and "error" in r.json(), f"bad window should be 422, got {r.status_code}"


def test_driver_cannot_use_predict(client, driver):
    r = client.post("/predict", headers=driver["h"], json={"samples": POTHOLE["samples"]})
    assert r.status_code == 403
