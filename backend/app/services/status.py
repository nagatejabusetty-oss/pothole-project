"""The ONLY place a pothole's status changes. Flow: docs/DB_SCHEMA.md.

    change_status(conn, pothole_id, to, actor_id, note)
    -> checks the move, updates status + status_changed_at, writes ONE pothole_events row, notifies.
    A wrong move raises StatusError (the API turns it into 409 {"error": "cannot go from X to Y"}).
"""
from app.services import notify

ALLOWED = {
    "detected": {"pending_inspection"},
    "pending_inspection": {"confirmed", "rejected"},
    "reopened": {"confirmed", "rejected"},
    "confirmed": {"repair_scheduled"},
    "repair_scheduled": {"fixed"},
    "fixed": {"reopened"},
    "rejected": {"reopened"},
}
NEEDS_INSPECTION = ("pending_inspection", "reopened")


class StatusError(Exception):
    pass


class PotholeNotFound(Exception):
    pass


def change_status(conn, pothole_id: int, to: str, actor_id: int | None = None, note: str | None = None,
                  vehicles: int | None = None) -> dict:
    """Runs inside the caller's transaction. Locks the pothole row.
    vehicles: how many vehicles triggered a threshold move (for the notification text)."""
    p = conn.execute("SELECT * FROM potholes WHERE id = %s FOR UPDATE", (pothole_id,)).fetchone()
    if p is None:
        raise PotholeNotFound(f"pothole {pothole_id} not found")
    frm = p["status"]
    if to not in ALLOWED.get(frm, set()):
        raise StatusError(f"cannot go from {frm} to {to}")
    p = conn.execute("UPDATE potholes SET status = %s, status_changed_at = now() WHERE id = %s RETURNING *",
                     (to, pothole_id)).fetchone()
    conn.execute("INSERT INTO pothole_events (pothole_id, from_status, to_status, actor_id, note) "
                 "VALUES (%s, %s, %s, %s, %s)", (pothole_id, frm, to, actor_id, note))
    notify.on_status_change(conn, p, to, actor_id, vehicles)
    return p
