"""In-app notifications (no email / SMS). Messages never contain accuracy numbers."""
from typing import Iterable

ADMIN_EVENTS = {  # status reached -> (notification type, message)
    "pending_inspection": ("threshold_reached", "Pothole #{id} was reported by {n} different vehicles: needs inspection."),
    "reopened": ("reopened", "Pothole #{id} was reported again by {n} vehicles after it was closed: reopened."),
    "confirmed": ("confirmed", "Pothole #{id} was confirmed by an inspector."),
    "rejected": ("rejected", "Pothole #{id} was marked fake by an inspector."),
    "fixed": ("fixed", "Pothole #{id} was marked fixed."),
}


def send(conn, user_ids: Iterable[int], pothole_id: int | None, type_: str, message: str) -> None:
    for uid in sorted(set(user_ids)):
        conn.execute("INSERT INTO notifications (user_id, pothole_id, type, message) VALUES (%s, %s, %s, %s)",
                     (uid, pothole_id, type_, message))


def admin_ids(conn) -> list[int]:
    return [r["id"] for r in conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active")]


def on_status_change(conn, pothole: dict, to: str, actor_id: int | None, vehicles: int | None = None) -> None:
    """Called by status.change_status. The actor never notifies themself."""
    pid = pothole["id"]
    if to in ADMIN_EVENTS:
        type_, msg = ADMIN_EVENTS[to]
        send(conn, [a for a in admin_ids(conn) if a != actor_id], pid, type_,
             msg.format(id=pid, n=pothole["vehicle_count"] if vehicles is None else vehicles))
    elif to == "repair_scheduled" and pothole["assigned_inspector_id"] not in (None, actor_id):
        due = pothole["repair_due_date"]
        send(conn, [pothole["assigned_inspector_id"]], pid, "repair_scheduled",
             f"Repair of pothole #{pid} is scheduled" + (f" by {due}." if due else "."))
