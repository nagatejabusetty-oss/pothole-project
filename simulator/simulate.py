"""Simulator: acts like many phones. Replays real fixture windows (ai/fixtures/windows.json) as trips
through the REAL batch endpoint. Python standard library only.

    python simulator/simulate.py --api http://localhost:4000 --drivers 3 --lat 12.9440 --lon 79.9580

Each simulated driver: register (or log in) -> vehicle (simulated) -> trip -> one gzip batch
(normal road, pothole, normal road) -> end trip -> wait until the batch is processed.
A failed upload is retried with the SAME seq (the server never counts it twice).
Everything it makes is marked simulated. The sensor data is real (RoadSens-4M windows), the trips are not.
"""
import argparse
import gzip
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIXTURES = json.loads((Path(__file__).resolve().parents[1] / "ai/fixtures/windows.json").read_text())
POTHOLE = next(f for f in FIXTURES if f["expected"]["label"] == "pothole")
NORMAL = next(f for f in FIXTURES if f["true_label"] == "normal" and f["expected"]["label"] == "normal")
CHANNELS = ["ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z"]


class Api:
    """Tiny JSON client. `send` can be replaced (tests pass FastAPI's TestClient)."""

    def __init__(self, base: str, send=None):
        self.base = base.rstrip("/")
        self.send = send or self._urllib

    def _urllib(self, method, path, body, headers):
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, json.loads(raw) if raw else None

    def call(self, method, path, json_body=None, token=None, gzip_body=False, **kw):
        json_body = kw.get("json", json_body)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = None if json_body is None else json.dumps(json_body).encode()
        if body is not None and gzip_body:
            body, headers["Content-Encoding"] = gzip.compress(body), "gzip"
        return self.send(method, path, body, headers)


def login(api: Api, email: str, password: str) -> str:
    status, body = api.call("POST", "/auth/login", json={"email": email, "password": password})
    if status != 200:
        raise RuntimeError(f"login {email} failed: {status} {body}")
    return body["access_token"]


def register_or_login(api: Api, email: str, password: str, name: str) -> str:
    status, body = api.call("POST", "/auth/register", json={"email": email, "password": password, "name": name})
    if status not in (201, 409):
        raise RuntimeError(f"register {email} failed: {status} {body}")
    return login(api, email, password)


def build_batch(seq: int, started_at: datetime, lat: float, lon: float, speed_mps: float = 4.0,
                windows=(NORMAL, POTHOLE, NORMAL)) -> dict:
    """Fixture windows back to back at 100 Hz. GPS: a fix every second at (lat, lon)."""
    samples = {c: [] for c in CHANNELS}
    for w in windows:
        for c in CHANNELS:
            samples[c] += w["samples"][c]
    n = len(samples["ax"])
    samples["t"] = [i * 10 for i in range(n)]
    gps = [{"t": t, "lat": lat, "lon": lon, "speed_mps": speed_mps} for t in range(0, n * 10, 1000)]
    return {"seq": seq, "started_at": started_at.isoformat(),
            "ended_at": (started_at + timedelta(milliseconds=(n - 1) * 10)).isoformat(),
            "samples": samples, "gps": gps}


def upload(api: Api, token: str, trip_id: int, batch: dict, tries: int = 3) -> dict:
    """POST one batch (gzip). Network error or 5xx -> wait and retry with the SAME seq."""
    for attempt in range(1, tries + 1):
        try:
            status, body = api.call("POST", f"/trips/{trip_id}/batches", json=batch, token=token, gzip_body=True)
            if status == 202:
                return body
            if status < 500:
                raise RuntimeError(f"batch seq {batch['seq']} refused: {status} {body}")
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == tries:
                raise
        time.sleep(attempt)
    raise RuntimeError(f"batch seq {batch['seq']} failed after {tries} tries")


def drive_trip(api: Api, token: str, lat: float, lon: float, label: str, vehicle_type: str = "car",
               started_at: datetime | None = None, wait_s: float = 60) -> list[dict]:
    """One simulated trip over (lat, lon). Returns the trip's batches once all are processed / failed."""
    _, vehicles = api.call("GET", "/vehicles/me", token=token)
    v = next((x for x in vehicles or [] if x["label"] == label), None)
    if v is None:
        status, v = api.call("POST", "/vehicles", token=token,
                             json={"type": vehicle_type, "label": label, "simulated": True})
        if status != 201:
            raise RuntimeError(f"vehicle failed: {status} {v}")
    status, trip = api.call("POST", "/trips", token=token, json={"vehicle_id": v["id"]})
    if status != 201:
        raise RuntimeError(f"trip failed: {status} {trip}")
    upload(api, token, trip["id"], build_batch(1, started_at or datetime.now(timezone.utc), lat, lon))
    api.call("POST", f"/trips/{trip['id']}/end", token=token)
    deadline = time.time() + wait_s
    while True:  # processing runs in the background on a real server
        _, batches = api.call("GET", f"/trips/{trip['id']}/batches", token=token)
        if batches and all(b["status"] != "received" for b in batches):
            return batches
        if time.time() > deadline:
            raise RuntimeError(f"trip {trip['id']}: batches not processed after {wait_s} s: {batches}")
        time.sleep(0.5)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:4000")
    ap.add_argument("--drivers", type=int, default=3)
    ap.add_argument("--lat", type=float, default=12.9440)
    ap.add_argument("--lon", type=float, default=79.9580)
    ap.add_argument("--password", default="sim-pass-123", help="password for the simulated driver accounts")
    a = ap.parse_args()
    api = Api(a.api)
    for i in range(1, a.drivers + 1):
        token = register_or_login(api, f"sim-driver{i}@demo.in", a.password, f"Sim driver {i}")
        batches = drive_trip(api, token, a.lat, a.lon, label=f"SIM-{i}")
        print(f"sim-driver{i}: " + ", ".join(f"seq {b['seq']} {b['status']} ({b['reports']} report)" for b in batches))
    print("done. Admin: check /notifications and /potholes/nearby")


if __name__ == "__main__":
    main()
