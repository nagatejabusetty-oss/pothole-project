"""Build sensor batches from ai/fixtures/windows.json (real windows with known model answers)."""
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIXTURES = json.loads((Path(__file__).resolve().parents[2] / "ai/fixtures/windows.json").read_text())
POTHOLE = next(f for f in FIXTURES if f["true_label"] == "pothole" and f["expected"]["label"] == "pothole")
NORMAL = next(f for f in FIXTURES if f["expected"]["label"] == "normal")
CHANNELS = ["ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z"]
T0 = datetime(2026, 12, 17, 8, 0, 0, tzinfo=timezone.utc)


def batch_body(seq=1, windows=(POTHOLE,), started_at=T0, gps="fixture", lat=None, lon=None):
    """One batch = the given fixture windows back to back at exactly 100 Hz (10 ms apart).
    gps="fixture": two fixes at the first window's lat/lon (start + end of the batch).
    gps=None: no GPS. Or pass a list of fixes."""
    samples = {c: [] for c in CHANNELS}
    for w in windows:
        for c in CHANNELS:
            samples[c] += w["samples"][c]
    n = len(samples["ax"])
    samples["t"] = [i * 10 for i in range(n)]
    lat = windows[0]["lat"] if lat is None else lat
    lon = windows[0]["lon"] if lon is None else lon
    if gps == "fixture":
        gps = [{"t": 0, "lat": lat, "lon": lon, "speed_mps": 4.0},
               {"t": (n - 1) * 10, "lat": lat, "lon": lon, "speed_mps": 4.0}]
    return {"seq": seq, "started_at": started_at.isoformat(),
            "ended_at": (started_at + timedelta(milliseconds=(n - 1) * 10)).isoformat(),
            "samples": samples, "gps": gps or []}


def gzip_json(body: dict) -> bytes:
    return gzip.compress(json.dumps(body).encode())
