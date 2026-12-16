"""Shared cleaning steps used by every dataset adapter."""
import numpy as np
import pandas as pd

EARTH_RADIUS_M = 6_371_000.0
HZ = 100
MAX_KMH = 150.0  # faster than this between two GPS fixes = GPS glitch


def haversine_m(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Distance in metres between two lat/lon points (arrays allowed)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dlmb = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def speed_from_gps(time: pd.Series, lat: pd.Series, lon: pd.Series, smooth_s: float = 1.0) -> pd.Series:
    """Speed in km/h from GPS positions.

    Only rows where the position really changed count as a new GPS fix.
    Speed between fixes = distance / time, held until the next fix (forward-fill),
    then smoothed with a ~1 s rolling median.
    """
    t = time.to_numpy(dtype=float)
    la = lat.to_numpy(dtype=float)
    lo = lon.to_numpy(dtype=float)
    changed = np.r_[True, (la[1:] != la[:-1]) | (lo[1:] != lo[:-1])]
    idx = np.flatnonzero(changed)
    speed = np.full(len(t), np.nan)
    if len(idx) >= 2:
        dist = haversine_m(la[idx[:-1]], lo[idx[:-1]], la[idx[1:]], lo[idx[1:]])
        dt = t[idx[1:]] - t[idx[:-1]]
        speed[idx[1:]] = dist / dt * 3.6  # m/s -> km/h
    speed[speed > MAX_KMH] = np.nan  # GPS jump: ignore, keep the previous speed
    s =pd.Series(speed, index=time.index).ffill().bfill()
    window = int(smooth_s * HZ) | 1  # odd number of samples
    return s.rolling(window, center=True, min_periods=1).median()
