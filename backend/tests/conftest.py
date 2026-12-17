"""Shared test setup.

Uses a SEPARATE database `pothole_test` in the same Docker container (docker compose up -d db).
It is dropped and rebuilt from the migrations once per test run. No mocking of the database.
"""
import os

# Must be set BEFORE the app (and its config) is imported.
ADMIN_URL = os.environ.get("TEST_ADMIN_DATABASE_URL", "postgresql://pothole:pothole@localhost:5432/pothole")
TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://pothole:pothole@localhost:5432/pothole_test")
os.environ["DATABASE_URL"] = TEST_URL

import psycopg  # noqa: E402
import pytest  # noqa: E402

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
def test_db() -> str:
    """Fresh test database with all migrations applied. Returns its URL."""
    _recreate_test_db()
    from db.migrate import migrate

    migrate(TEST_URL)
    return TEST_URL


@pytest.fixture(autouse=True)
def clean_tables(test_db):
    """Empty every app table after each test (keeps PostGIS and the migration list)."""
    yield
    with psycopg.connect(test_db, autocommit=True) as conn:
        rows = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        tables = [r[0] for r in rows if r[0] not in KEEP_TABLES]
        if tables:
            names = ", ".join(f'"{t}"' for t in tables)  # names come from pg_tables, not user input
            conn.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from main import app

    with TestClient(app) as c:
        yield c
