"""Trips + sensor batch upload. Drivers only touch their OWN trips (else 404, never 403)."""
import zlib

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.auth import require_role
from app.db import connect
from app.schemas import BatchAccepted, BatchIn, BatchOut, TripIn, TripOut
from app.services.ingest import process_batch

router = APIRouter(prefix="/trips", tags=["trips"])
TRIP_COLS = "t.id, t.vehicle_id, t.status, t.started_at, t.ended_at, t.simulated"
MAX_BODY = 5 * 1024 * 1024        # bytes on the wire (gzip allowed)
MAX_UNZIPPED = 25 * 1024 * 1024   # stops a "zip bomb"


def _own_trip(conn, trip_id: int, user: dict) -> dict:
    trip = conn.execute(
        f"SELECT {TRIP_COLS} FROM trips t JOIN vehicles v ON v.id = t.vehicle_id "
        "WHERE t.id = %s AND v.owner_id = %s", (trip_id, user["id"])).fetchone()
    if trip is None:
        raise HTTPException(404, "trip not found")
    return trip


@router.post("", response_model=TripOut, status_code=201)
def start_trip(body: TripIn, user: dict = Depends(require_role("driver"))):
    with connect() as conn:
        v = conn.execute("SELECT id, simulated FROM vehicles WHERE id = %s AND owner_id = %s",
                         (body.vehicle_id, user["id"])).fetchone()
        if v is None:
            raise HTTPException(404, "vehicle not found")
        return conn.execute(
            "INSERT INTO trips (vehicle_id, simulated) VALUES (%s, %s) "
            "RETURNING id, vehicle_id, status, started_at, ended_at, simulated", (v["id"], v["simulated"])).fetchone()


@router.post("/{trip_id}/end", response_model=TripOut)
def end_trip(trip_id: int, user: dict = Depends(require_role("driver"))):
    with connect() as conn:
        _own_trip(conn, trip_id, user)
        row = conn.execute(
            "UPDATE trips SET status = 'ended', ended_at = now() WHERE id = %s AND status = 'active' "
            "RETURNING id, vehicle_id, status, started_at, ended_at, simulated", (trip_id,)).fetchone()
    if row is None:
        raise HTTPException(409, "trip already ended")
    return row


async def _read_body(request: Request) -> bytes:
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > MAX_BODY:
        raise HTTPException(413, "body too big (max 5 MB)")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY:
            raise HTTPException(413, "body too big (max 5 MB)")
    if request.headers.get("content-encoding", "").lower() == "gzip":
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            out = d.decompress(bytes(raw), MAX_UNZIPPED)
        except zlib.error:
            raise HTTPException(422, "body is not valid gzip")
        if d.unconsumed_tail:
            raise HTTPException(413, "body too big after unzip")
        return out
    return bytes(raw)


def _save_batch(trip_id: int, user: dict, b: BatchIn) -> tuple[dict, bool]:
    """Insert the batch as 'received'. Same (trip, seq) again -> the first row, not new."""
    with connect() as conn:
        trip = _own_trip(conn, trip_id, user)
        old = conn.execute("SELECT id AS batch_id, seq, status FROM sensor_batches WHERE trip_id = %s AND seq = %s",
                           (trip_id, b.seq)).fetchone()
        if old:
            return old, False
        if trip["status"] != "active":
            raise HTTPException(409, "trip already ended")
        n, span_s = len(b.samples.t), (b.samples.t[-1] - b.samples.t[0]) / 1000
        row = conn.execute(
            "INSERT INTO sensor_batches (trip_id, seq, started_at, ended_at, raw_rate_hz, sample_count) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (trip_id, seq) DO NOTHING "
            "RETURNING id AS batch_id, seq, status",
            (trip_id, b.seq, b.started_at, b.ended_at, (n - 1) / span_s, n)).fetchone()
        if row is None:  # another request with the same seq won the race
            row = conn.execute("SELECT id AS batch_id, seq, status FROM sensor_batches "
                               "WHERE trip_id = %s AND seq = %s", (trip_id, b.seq)).fetchone()
            return row, False
        return row, True


@router.post("/{trip_id}/batches", response_model=BatchAccepted, status_code=202)
async def upload_batch(trip_id: int, request: Request, background: BackgroundTasks,
                       user: dict = Depends(require_role("driver"))):
    """Body: see BatchIn (.claude/rules/backend.md). Saved as 'received', processed in the background."""
    raw = await _read_body(request)
    try:
        batch = BatchIn.model_validate_json(raw)
    except ValidationError as e:
        raise RequestValidationError(e.errors())
    row, is_new = await run_in_threadpool(_save_batch, trip_id, user, batch)
    if is_new:
        background.add_task(process_batch, row["batch_id"], batch)
    return row


@router.get("/{trip_id}/batches", response_model=list[BatchOut])
def list_batches(trip_id: int, user: dict = Depends(require_role("driver", "admin"))):
    with connect() as conn:
        if user["role"] == "driver":
            _own_trip(conn, trip_id, user)
        elif conn.execute("SELECT 1 FROM trips WHERE id = %s", (trip_id,)).fetchone() is None:
            raise HTTPException(404, "trip not found")
        return conn.execute(
            "SELECT b.id, b.seq, b.started_at, b.ended_at, b.raw_rate_hz, b.sample_count, b.window_count, "
            "b.pothole_windows, b.status, b.error, b.created_at, "
            "(SELECT count(*) FROM reports r WHERE r.batch_id = b.id) AS reports "
            "FROM sensor_batches b WHERE b.trip_id = %s ORDER BY b.seq", (trip_id,)).fetchall()
