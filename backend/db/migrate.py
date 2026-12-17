"""Apply new SQL files from db/migrations/ in name order.  Run from backend/:  python -m db.migrate

Safe to run again: each file runs once and is recorded in schema_migrations.
Safe on many servers at once: a pg_advisory_lock lets only one server migrate at a time.
"""
from pathlib import Path

import psycopg

MIGRATIONS = Path(__file__).resolve().parent / "migrations"
LOCK_KEY = 7_710_001  # any fixed number; same on every server


def migrate(db_url: str | None = None) -> list[str]:
    """Returns the names of the files applied in this run (empty if already up to date)."""
    if db_url is None:
        from app.config import settings
        db_url = settings.database_url

    applied: list[str] = []
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
            done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
            for f in sorted(MIGRATIONS.glob("*.sql")):
                if f.name in done:
                    continue
                with conn.transaction():  # the file and its record succeed or fail together
                    conn.execute(f.read_text())
                    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
                applied.append(f.name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return applied


if __name__ == "__main__":
    names = migrate()
    print(f"migrations applied: {names}" if names else "database is up to date")
