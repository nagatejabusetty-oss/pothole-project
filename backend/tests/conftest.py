"""Shared test setup.

Uses a SEPARATE database `pothole_test` in the same Docker container (docker compose up -d db).
It is dropped and rebuilt from the migrations once per test run. No mocking of the database.
"""
import os

# Must be set BEFORE the app (and its config) is imported.
ADMIN_URL = os.environ.get("TEST_ADMIN_DATABASE_URL", "postgresql://pothole:pothole@localhost:5432/pothole")
TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://pothole:pothole@localhost:5432/pothole_test")
os.environ["DATABASE_URL"] = TEST_URL
os.environ["JWT_SECRET"] = "test-secret-for-pytest-only-at-least-32-chars"
os.environ["BCRYPT_ROUNDS"] = "4"  # fast hashing in tests only

from pathlib import Path  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402

SEED_SETTINGS = (Path(__file__).resolve().parents[1] / "db/migrations/002_seed_settings.sql").read_text()

# Tables that cleanup must never empty.
KEEP_TABLES = {"schema_migrations", "spatial_ref_sys"}


def _recreate_test_db() -> None:
    try:
        conn = psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as e:
        pytest.exit(f"Cannot reach the database. Run `docker compose up -d db` first.\n{e}", returncode=2)
    with conn:
        conn.execute("DROP DATABASE IF EXISTS pothole_test WITH (FORCE)")
        conn.execute("CREATE DATABASE pothole_test")


@pytest.fixture(scope="session", autouse=True)
def test_db() -> str | None:
    """Fresh test database with all migrations applied. Returns its URL.
    With API_URL set (e2e against a running server) there is no local test database: returns None."""
    if os.environ.get("API_URL"):
        return None
    _recreate_test_db()
    from db.migrate import migrate

    migrate(TEST_URL)
    return TEST_URL


@pytest.fixture(autouse=True)
def clean_tables(test_db):
    """Empty every app table after each test (keeps PostGIS and the migration list).
    Settings go back to their defaults."""
    yield
    if test_db is None:
        return
    with psycopg.connect(test_db, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        tables = [r[0] for r in rows if r[0] not in KEEP_TABLES]
        if tables:
            names = ", ".join(f'"{t}"' for t in tables)  # names come from pg_tables, not user input
            conn.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
        conn.execute(SEED_SETTINGS)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as c:
        yield c


# ---------- helpers (factories) ----------

@pytest.fixture
def db(test_db):
    """A plain connection for checking rows directly (autocommit, rows as dicts)."""
    from psycopg.rows import dict_row

    with psycopg.connect(test_db, autocommit=True, row_factory=dict_row) as conn:
        yield conn


@pytest.fixture
def make_user(test_db):
    """make_user(role="driver", email=None, password="secret123", is_active=True) -> dict with id, email,
    password, role. Inserts straight into the DB (admins/inspectors cannot self-register)."""
    from app.auth import hash_password

    counter = {"n": 0}

    def _make(role="driver", email=None, password="secret123", name=None, is_active=True):
        counter["n"] += 1
        email = email or f"{role}{counter['n']}@demo.in"
        with psycopg.connect(test_db, autocommit=True) as conn:
            uid = conn.execute(
                "INSERT INTO users (email, password_hash, name, role, is_active) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (email, hash_password(password), name or f"{role.title()} {counter['n']}", role, is_active),
            ).fetchone()[0]
        return {"id": uid, "email": email, "password": password, "role": role}

    return _make


@pytest.fixture
def auth_header(client):
    """auth_header(user) -> {"Authorization": "Bearer <token>"} by logging in through the API."""
    def _header(user):
        r = client.post("/auth/login", json={"email": user["email"], "password": user["password"]})
        assert r.status_code == 200, f"login for {user['email']} failed: {r.status_code} {r.text}"
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _header


@pytest.fixture
def make_pothole(test_db):
    """make_pothole(status="pending_inspection", lat=12.0, lon=80.0, assigned_to=None, level="medium") -> id.
    Direct insert for API tests (the pipeline itself is tested in test_cluster_status.py)."""
    def _make(status="pending_inspection", lat=12.0, lon=80.0, assigned_to=None, level="medium"):
        with psycopg.connect(test_db, autocommit=True) as conn:
            return conn.execute(
                "INSERT INTO potholes (geom, status, assigned_inspector_id, severity_level, avg_severity, "
                "max_severity, report_count, vehicle_count) VALUES "
                "(ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s, %s, %s, 2.5, 3.0, 3, 3) RETURNING id",
                (lon, lat, status, assigned_to, level)).fetchone()[0]
    return _make
