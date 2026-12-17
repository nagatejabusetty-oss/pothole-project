"""scripts/seed.py: demo data. Must be safe to run twice."""
TABLES = ["users", "vehicles", "trips", "sensor_batches", "reports", "potholes", "inspections",
          "pothole_events", "notifications", "osm_features"]


def _counts(db):
    return {t: db.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in TABLES}


def test_seed_runs_twice_without_duplicates(test_db, db):
    from scripts.seed import seed

    seed(test_db, password="demo-pass-123")
    first = _counts(db)
    assert first["users"] >= 3 and first["potholes"] >= 5 and first["osm_features"] >= 1, f"seed made too little: {first}"
    seed(test_db, password="demo-pass-123")
    assert _counts(db) == first, f"second run must not add rows: {first} -> {_counts(db)}"


def test_seed_makes_every_demo_status_and_marks_history_simulated(test_db, db):
    from scripts.seed import seed

    seed(test_db, password="demo-pass-123")
    statuses = {r["status"] for r in db.execute("SELECT status FROM potholes")}
    for s in ("detected", "pending_inspection", "confirmed", "repair_scheduled", "fixed"):
        assert s in statuses, f"demo needs a {s} pothole, got {statuses}"
    not_sim = db.execute("SELECT count(*) AS n FROM reports WHERE NOT simulated").fetchone()["n"]
    assert not_sim == 0, "every seeded report must be marked simulated"
    grew = db.execute("SELECT count(*) AS n FROM notifications WHERE type = 'severity_grew'").fetchone()["n"]
    assert grew >= 1, "the growing pothole should raise a severity_grew notification"


def test_seeded_admin_can_log_in(test_db, client):
    from scripts.seed import seed

    seed(test_db, password="demo-pass-123")
    r = client.post("/auth/login", json={"email": "admin@demo.in", "password": "demo-pass-123"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin", r.text
