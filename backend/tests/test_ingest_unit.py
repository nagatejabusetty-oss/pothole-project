"""Pure pipeline steps (no database, no model)."""
import numpy as np

from app.services import ingest


def _channels(n):
    return {c: np.zeros(n) for c in ingest.CHANNELS}


def test_resample_60hz_gives_exactly_100hz():
    t = np.arange(0, 10_000, 1000 / 60)  # 60 Hz for 10 s
    grid, data = ingest.resample(t, _channels(len(t)))
    steps = np.diff(grid)
    assert np.allclose(steps, 10.0), f"every step should be 10 ms (100 Hz), got {set(np.round(steps, 3))}"
    assert len(grid) == int((t[-1] - t[0]) // 10) + 1, f"wrong sample count {len(grid)}"
    assert all(len(v) == len(grid) for v in data.values()), "every channel must have the grid length"


def test_resample_interpolates_values_linearly():
    t = np.array([0.0, 20.0])
    ch = _channels(2)
    ch["az"] = np.array([0.0, 2.0])
    grid, data = ingest.resample(t, ch)
    assert list(grid) == [0.0, 10.0, 20.0] and list(data["az"]) == [0.0, 1.0, 2.0], f"got {data['az']}"


def test_120s_batch_gives_expected_window_count():
    t = np.arange(0, 120_000, 1000 / 60)
    grid, _ = ingest.resample(t, _channels(len(t)))
    starts = ingest.window_starts(t, grid)
    expected = (len(grid) - ingest.WIN) // ingest.STEP + 1  # 2 s windows, 0.25 s step
    assert len(starts) == expected, f"120 s at 100 Hz should give {expected} windows, got {len(starts)}"
    assert starts[1] - starts[0] == 25, "step must be 25 samples (0.25 s)"


def test_windows_over_a_gap_bigger_than_02s_are_skipped():
    t = np.concatenate([np.arange(0, 5000, 10.0), np.arange(5500, 10_000, 10.0)])  # 0.5 s hole at 5 s
    grid, _ = ingest.resample(t, _channels(len(t)))
    starts = ingest.window_starts(t, grid)
    for s in starts:
        w0, w1 = grid[s], grid[s + ingest.WIN - 1]
        assert not (w0 < 5500 and w1 > 4990), f"window {w0}-{w1} ms covers the gap and must be skipped"
    no_gap = ingest.window_starts(np.arange(0, 10_000, 10.0), grid)
    assert len(starts) < len(no_gap), "some windows should be dropped because of the gap"


def test_gps_at_interpolates_between_fixes():
    gps = [{"t": 0, "lat": 10.0, "lon": 20.0, "speed_mps": 2.0},
           {"t": 2000, "lat": 10.002, "lon": 20.0, "speed_mps": 4.0}]
    lat, lon, speed = ingest.gps_at(gps, 1000)
    assert abs(lat - 10.001) < 1e-9 and lon == 20.0 and abs(speed - 3.0) < 1e-9, f"got {(lat, lon, speed)}"


def test_gps_at_without_fix_is_none():
    assert ingest.gps_at([], 1000) is None, "no GPS at all -> no position"
    far = [{"t": 0, "lat": 10.0, "lon": 20.0}]
    assert ingest.gps_at(far, 60_000) is None, "nearest fix 60 s away -> no position"


def _hit(centre_ms, severity, confidence=0.9):
    return {"centre_ms": centre_ms, "severity": severity, "confidence": confidence,
            "lat": 10.0, "lon": 20.0, "speed_mps": 5.0}


def test_pothole_windows_1s_apart_merge_into_one_report():
    groups = ingest.merge_hits([_hit(1000, 2.0, 0.6), _hit(2000, 3.0, 0.8)], gap_s=2)
    assert len(groups) == 1, f"windows 1 s apart should be ONE report, got {len(groups)}"
    assert groups[0]["severity"] == 3.0 and groups[0]["confidence"] == 0.8, "report keeps max severity + confidence"


def test_pothole_windows_5s_apart_stay_two_reports():
    groups = ingest.merge_hits([_hit(1000, 2.0), _hit(6000, 3.0)], gap_s=2)
    assert len(groups) == 2, f"windows 5 s apart should be 2 reports, got {len(groups)}"


def test_speed_band():
    assert [ingest.speed_band(v) for v in (None, 10, 29.9, 30, 60, 60.1)] == \
        [None, "slow", "slow", "mid", "mid", "fast"]
