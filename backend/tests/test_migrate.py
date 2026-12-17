"""db/migrate.py must be safe to run again (the Docker image runs it on every start)."""
import os
import subprocess
import sys
from pathlib import Path

import psycopg

BACKEND = Path(__file__).resolve().parents[1]


def _run_migrate(db_url: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": db_url}
    # Same command as the Dockerfile: python -m db.migrate (from backend/)
    return subprocess.run([sys.executable, "-m", "db.migrate"], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=60)


def _migration_count(db_url: str) -> int:
    with psycopg.connect(db_url) as conn:
        return conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]


def test_migrate_runs_twice_without_error(test_db):
    first = _run_migrate(test_db)
    assert first.returncode == 0, f"first migrate run failed:\n{first.stderr}"
    count_after_first = _migration_count(test_db)

    second = _run_migrate(test_db)
    assert second.returncode == 0, f"second migrate run failed (not safe to run again):\n{second.stderr}"
    assert _migration_count(test_db) == count_after_first, "second run must not apply migrations again"


def test_postgis_extension_exists_after_migrate(test_db):
    with psycopg.connect(test_db) as conn:
        row = conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'postgis'").fetchone()
    assert row is not None, "migrate should create the postgis extension"
