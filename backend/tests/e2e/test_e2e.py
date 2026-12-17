"""End to end: 3 simulated drivers -> admin notified -> assign -> inspector real -> repair -> fixed.

Default: runs the real app in-process (TestClient) on the test database.
Against a running server (Phase 9):
    API_URL=https://your.domain/api E2E_ADMIN_EMAIL=... E2E_ADMIN_PASSWORD=... pytest tests/e2e
"""
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # repo root, for simulator/
from simulator import simulate as sim  # noqa: E402

API_URL = os.environ.get("API_URL")


@pytest.fixture
def api(request):
    if API_URL:
        return sim.Api(API_URL)
    client = request.getfixturevalue("client")

    def send(method, path, body, headers):
        r = client.request(method, path, content=body, headers=headers)
        return r.status_code, (r.json() if r.content else None)
    return sim.Api("http://testserver", send=send)


@pytest.fixture
def admin_token(api, request):
    if API_URL:
        email, pw = os.environ.get("E2E_ADMIN_EMAIL"), os.environ.get("E2E_ADMIN_PASSWORD")
        if not (email and pw):
            pytest.skip("set E2E_ADMIN_EMAIL and E2E_ADMIN_PASSWORD to run against API_URL")
    else:
        u = request.getfixturevalue("make_user")("admin")
        email, pw = u["email"], u["password"]
    return sim.login(api, email, pw)


def test_three_drivers_to_fixed(api, admin_token):
    tag = f"{random.randrange(10**8):08d}"
    # a fresh random spot on the demo road, so a shared server's old data does not interfere
    lat, lon = 12.90 + random.random() * 0.05, 79.90 + random.random() * 0.05
    pw = "e2e-pass-123"

    status, insp = api.call("POST", "/admin/users", token=admin_token, json={
        "email": f"e2e-insp-{tag}@demo.in", "password": pw, "name": "E2E Inspector", "role": "inspector"})
    assert status == 201, insp

    for i in range(3):
        token = sim.register_or_login(api, f"e2e-{tag}-d{i}@demo.in", pw, f"E2E driver {i}")
        batches = sim.drive_trip(api, token, lat, lon, label=f"E2E-{tag}-{i}")
        assert [b["status"] for b in batches] == ["processed"], f"driver {i} batches: {batches}"

    status, near = api.call("GET", f"/potholes/nearby?lat={lat}&lon={lon}&radius_km=0.1", token=admin_token)
    assert status == 200 and len(near) == 1, f"3 passes over one spot -> ONE pothole, got {near}"
    p = near[0]
    assert p["status"] == "pending_inspection" and p["vehicle_count"] == 3, f"should need inspection: {p}"

    _, notes = api.call("GET", "/notifications?limit=200", token=admin_token)
    assert any(n["type"] == "threshold_reached" and n["pothole_id"] == p["id"] for n in notes["items"]), \
        "admin must get a threshold_reached notification"

    status, _ = api.call("PATCH", f"/potholes/{p['id']}/assign", token=admin_token, json={"inspector_id": insp["id"]})
    assert status == 200
    insp_token = sim.login(api, insp["email"], pw)
    _, queue = api.call("GET", "/inspections/queue", token=insp_token)
    assert [q["id"] for q in queue] == [p["id"]], f"inspector queue: {queue}"

    status, res = api.call("POST", f"/potholes/{p['id']}/inspections", token=insp_token,
                           json={"verdict": "real", "observed_level": "medium", "notes": "e2e"})
    assert status == 201 and res["pothole"]["status"] == "confirmed", res
    status, res = api.call("PATCH", f"/potholes/{p['id']}/schedule-repair", token=admin_token,
                           json={"repair_due_date": (date.today() + timedelta(days=3)).isoformat()})
    assert status == 200 and res["status"] == "repair_scheduled", res
    status, res = api.call("PATCH", f"/potholes/{p['id']}/fixed", token=insp_token, json={"note": "e2e patched"})
    assert status == 200 and res["status"] == "fixed", res

    _, detail = api.call("GET", f"/potholes/{p['id']}", token=admin_token)
    assert [e["to_status"] for e in detail["events"]] == \
        ["pending_inspection", "confirmed", "repair_scheduled", "fixed"], f"events: {detail['events']}"
