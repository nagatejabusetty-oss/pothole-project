"""2-second windows -> feature table.

Used by training AND by the backend /predict, so it must only need numpy + pandas
(no torch, no file reads at import time).

Sample channels per window (100 Hz, 200 samples):
    ax ay az (accel without gravity, m/s^2), gx gy gz (gyro, rad/s),
    grav_x grav_y grav_z (gravity, m/s^2), speed (km/h)
"""
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

HZ = 100
WIN = 2 * HZ        # 200 samples
STEP = HZ           # 1.0 s step (50% overlap)
CENTRE = slice(HZ // 2, HZ // 2 + HZ)  # centre 1 s of the window
MIN_SPEED = 5.0     # km/h floor when dividing jolt by speed
GAP_S = 0.015       # time jump bigger than this = rows were dropped, start a new segment

SPEED_FEATURES = ["speed", "speed_drop", "jolt_over_speed"]
FEATURES = ["vert_peak", "vert_std", "vert_range", "vert_rms", "jerk", "gyro_peak",
            "hacc_peak"] + SPEED_FEATURES
CHANNELS = ["vert", "hacc", "gyro_mag"]  # mounting-independent channels for the CNN
SAMPLE_COLS = ["ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z", "speed"]
CLASSES = ["normal", "bump", "pothole"]  # class index = position in this list


def split_vertical(acc: np.ndarray, grav: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """acc, grav: (..., 3). Returns vertical jolt (...) and horizontal magnitude (...)."""
    unit = grav / np.maximum(np.linalg.norm(grav, axis=-1, keepdims=True), 1e-6)
    vert = (acc * unit).sum(axis=-1)
    horiz = acc - vert[..., None] * unit
    return vert, np.linalg.norm(horiz, axis=-1)


def window_channels(w: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """w: dict of (n, WIN) arrays for SAMPLE_COLS. Returns vert, hacc, gyro_mag, speed."""
    acc = np.stack([w["ax"], w["ay"], w["az"]], axis=-1)
    grav = np.stack([w["grav_x"], w["grav_y"], w["grav_z"]], axis=-1)
    gyro = np.stack([w["gx"], w["gy"], w["gz"]], axis=-1)
    vert, hacc = split_vertical(acc, grav)
    return {"vert": vert, "hacc": hacc, "gyro_mag": np.linalg.norm(gyro, axis=-1), "speed": w["speed"]}


def compute_features(w: Dict[str, np.ndarray]) -> pd.DataFrame:
    """The ONE feature function. w: dict of (n, WIN) arrays. Returns n rows, columns FEATURES."""
    c = window_channels(w)
    vert, speed = c["vert"], c["speed"]
    half = HZ // 2
    peak = np.abs(vert).max(axis=1)
    mean_speed = speed.mean(axis=1)
    out = {
        "vert_peak": peak,
        "vert_std": vert.std(axis=1),
        "vert_range": vert.max(axis=1) - vert.min(axis=1),
        "vert_rms": np.sqrt((vert ** 2).mean(axis=1)),
        "jerk": np.abs(np.diff(vert, axis=1)).max(axis=1) * HZ,
        "gyro_peak": c["gyro_mag"].max(axis=1),
        "hacc_peak": c["hacc"].max(axis=1),
        "speed": mean_speed,
        "speed_drop": speed[:, :half].mean(axis=1) - speed[:, -half:].mean(axis=1),
        "jolt_over_speed": peak / np.maximum(mean_speed, MIN_SPEED),
    }
    return pd.DataFrame(out, columns=FEATURES)


def features_from_window(samples: Dict[str, object]) -> pd.DataFrame:
    """For /predict: ONE window of raw samples -> one feature row (columns FEATURES).

    samples: dict with keys SAMPLE_COLS, each a list of WIN (=200) numbers.
    `speed` is optional (the shipped no-speed model does not use it): missing -> NaN speed
    features. It may also be one number: it is repeated, so speed_drop becomes 0.
    """
    missing = [k for k in SAMPLE_COLS if k not in samples and k != "speed"]
    if missing:
        raise ValueError(f"missing keys: {missing}")
    w = {}
    for k in SAMPLE_COLS:
        a = np.asarray(samples.get(k, np.nan), dtype=float)
        if k == "speed" and a.ndim == 0:
            a = np.full(WIN, float(a))
        if a.shape != (WIN,):
            raise ValueError(f"{k}: need {WIN} samples, got shape {a.shape}")
        w[k] = a[None, :]
    return compute_features(w)


def _segments(time: np.ndarray) -> np.ndarray:
    """Segment id per row: a new segment starts wherever rows were dropped."""
    return np.r_[0, np.cumsum(np.diff(time) > GAP_S)]


def window_label(codes: np.ndarray) -> np.ndarray:
    """codes: (n, WIN) class indices. pothole if any in centre 1 s, else bump, else normal."""
    centre = codes[:, CENTRE]
    out = np.zeros(len(codes), dtype=int)
    out[(centre == 1).any(axis=1)] = 1
    out[(centre == 2).any(axis=1)] = 2
    return out


def build_windows(df: pd.DataFrame):
    """Common-format DataFrame -> (meta+features DataFrame, channel array (n, 3, WIN)).

    Windows never cross a time gap, so dropped label spans never leak into a window.
    """
    feats, chans = [], []
    code = df["label"].map({c: i for i, c in enumerate(CLASSES)}).to_numpy()
    for sid, g in df.groupby("session_id", sort=False):
        g = g.sort_values("time")
        idx = g.index.to_numpy()
        seg = _segments(g["time"].to_numpy())
        for s in np.unique(seg):
            rows = idx[seg == s]
            if len(rows) < WIN:
                continue
            sub = df.loc[rows]
            w = {k: sliding_window_view(sub[k].to_numpy(float), WIN)[::STEP] for k in SAMPLE_COLS}
            ch = window_channels(w)
            f = compute_features(w)
            lab = window_label(sliding_window_view(code[rows], WIN)[::STEP])
            centre_row = np.arange(0, len(rows) - WIN + 1, STEP) + WIN // 2
            meta = pd.DataFrame({
                "session_id": sid, "source": sub["source"].iloc[0],
                "label": [CLASSES[i] for i in lab],
                "lat": sub["lat"].to_numpy()[centre_row], "lon": sub["lon"].to_numpy()[centre_row],
                "t_centre": sub["time"].to_numpy()[centre_row],
            })
            feats.append(pd.concat([meta, f], axis=1))
            chans.append(np.stack([ch[k] for k in CHANNELS], axis=1).astype(np.float32))
    table = pd.concat(feats, ignore_index=True)
    return table, np.concatenate(chans)
