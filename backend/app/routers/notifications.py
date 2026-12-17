from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import get_current_user
from app.db import connect
from app.schemas import NotificationList, NotificationOut

router = APIRouter(prefix="/notifications", tags=["notifications"])
COLS = "id, pothole_id, type, message, read_at, created_at"


@router.get("", response_model=NotificationList)
def my_notifications(unread_only: bool = False, limit: int = Query(default=50, ge=1, le=200),
                     user: dict = Depends(get_current_user)):
    with connect() as conn:
        unread = conn.execute("SELECT count(*) AS n FROM notifications WHERE user_id = %s AND read_at IS NULL",
                              (user["id"],)).fetchone()["n"]
        items = conn.execute(
            f"SELECT {COLS} FROM notifications WHERE user_id = %s "
            + ("AND read_at IS NULL " if unread_only else "") + "ORDER BY created_at DESC, id DESC LIMIT %s",
            (user["id"], limit)).fetchall()
    return {"unread_count": unread, "items": items}


@router.patch("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: dict = Depends(get_current_user)):
    """Own notifications only (someone else's -> 404). Safe to call again."""
    with connect() as conn:
        row = conn.execute(
            f"UPDATE notifications SET read_at = coalesce(read_at, now()) WHERE id = %s AND user_id = %s "
            f"RETURNING {COLS}", (notification_id, user["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "notification not found")
    return row
