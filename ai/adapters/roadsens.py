"""RoadSens-4M -> common format parquet.

Run from the ai/ folder:  python -m adapters.roadsens
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from features import split_vertical
from preprocess import speed_from_gps

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data/raw/roadsens/combined/Combined CSV with GIS and Weather Data"
OUT = ROOT / "data/processed/roadsens.parquet"

SKIP = {"99.csv"}  # broken file, no annotation column
KEEP_S = 2.0       # keep label only for the first 2 s of a labelled span
GAP_S = 2.0        # unlabelled rows count as normal only if > 2 s from any label
PEAK_BEFORE, PEAK_AFTER, HALF_S = 1.0, 5.0, 1.0  # rule "peak": search window, label half-width
LABELS = {"Pothole": "pothole", "Bump": "bump"}

COLS = ["time", "ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z",
        "lat", "lon", "speed", "label", "session_id", "source"]
RENAME = {
    "accelerometer_x": "ax", "accelerometer_y": "ay", "accelerometer_z": "az",
    "gyroscope_x": "gx", "gyroscope_y": "gy", "gyroscope_z": "gz",
    "gravity_x": "grav_x", "gravity_y": "grav_y", "gravity_z": "grav_z",
    "location_latitude": "lat", "location_longitude": "lon",
}


def label_rows(t: np.ndarray, text: pd.Series, vert: np.ndarray, rule: str = "press") -> pd.Series:
    """Turn long annotation spans into clean per-row labels.

    rule "press" (default): first KEEP_S seconds of a span -> pothole / bump
    rule "peak": the biggest jolt in [press - PEAK_BEFORE, min(end, press + PEAK_AFTER)],
                 label 1 s on each side of it (same for bumps)
    Rest of the span, and rows within GAP_S of it -> NaN (dropped later).
    Rows far (> GAP_S) from every span -> normal. Pothole wins when blocks overlap.
    """
    assert rule in ("press", "peak"), rule
    label = pd.Series(np.nan, index=text.index, dtype=object)
    has = text.notna().to_numpy()
    if not has.any():
        label[:] = "normal"
        return label
    run_id = (text.ne(text.shift())).cumsum()
    near = np.zeros(len(t), dtype=bool)
    blocks = []  # (kind, boolean row mask)
    for _, g in text[has].groupby(run_id[has]):
        pos = text.index.get_indexer(g.index)
        start, end = t[pos[0]], t[pos[-1]]
        lo_near, hi_near = start, end
        rows = np.zeros(len(t), dtype=bool)
        if rule == "press":
            rows[pos[t[pos] < start + KEEP_S]] = True
        else:
            search = (t >= start - PEAK_BEFORE) & (t <= min(end, start + PEAK_AFTER))
            t_peak = t[search][np.argmax(np.abs(vert[search]))]
            rows = (t >= t_peak - HALF_S) & (t < t_peak + HALF_S)
            lo_near, hi_near = min(start, t_peak - HALF_S), max(end, t_peak + HALF_S)
        blocks.append((LABELS[g.iloc[0]], rows))
        near |= (t >= lo_near - GAP_S) & (t <= hi_near + GAP_S)
    for want in ("bump", "pothole"):  # pothole is written last, so it wins overlaps
        for kind, rows in blocks:
            if kind == want:
                label[rows] = kind
    label[~near] = "normal"
    return label


def annotation_runs(path: Path) -> list:
    """[(kind, start, end)] in session time (seconds from the first row), for the real annotations."""
    head = pd.read_csv(path, nrows=0).columns
    if "annotation_text" not in head:
        return []
    df = pd.read_csv(path, usecols=["seconds_elapsed", "annotation_text"]).sort_values("seconds_elapsed")
    t = df["seconds_elapsed"].to_numpy(float) - df["seconds_elapsed"].iloc[0]
    text = df["annotation_text"].reset_index(drop=True)
    run_id = text.ne(text.shift()).cumsum()
    return [(LABELS[g.iloc[0]], float(t[g.index[0]]), float(t[g.index[-1]]))
            for _, g in text[text.notna()].groupby(run_id[text.notna()])]


def load_file(path: Path, rule: str = "press", label: bool = True) -> pd.DataFrame:
    """label=False keeps every row with label NaN (continuous data for event-level tests)."""
    df = pd.read_csv(path)
    if "annotation_text" not in df.columns:
        df["annotation_text"] = np.nan
    df = df.sort_values("seconds_elapsed").reset_index(drop=True)
    t = df["seconds_elapsed"].to_numpy(dtype=float)
    out = df.rename(columns=RENAME)
    out["time"] = t - t[0]
    # Some normal files have no GPS. Keep lat/lon/speed empty (NaN), never invent them.
    for c in ("lat", "lon"):
        if c not in out.columns:
            out[c] = np.nan
    has_gps = out[["lat", "lon"]].notna().all(axis=1).any()
    if has_gps:
        out["speed"] = speed_from_gps(out["time"], out["lat"], out["lon"])
    else:
        out["speed"] = np.nan
        out["lat"] = np.nan  # no half coordinates (rs_87 had latitude only)
        out["lon"] = np.nan
    if label:
        acc = df[["accelerometer_x", "accelerometer_y", "accelerometer_z"]].to_numpy()
        grav = df[["gravity_x", "gravity_y", "gravity_z"]].to_numpy()
        out["label"] = label_rows(t, df["annotation_text"], split_vertical(acc, grav)[0], rule)
    else:
        out["label"] = np.nan
    out["session_id"] = "rs_" + path.stem.split(" ")[0]
    out["source"] = "roadsens"
    return out[COLS]


def load(raw_dir: Path = RAW_DIR, rule: str = "press") -> pd.DataFrame:
    files = sorted((raw_dir / "Road Anomalies").rglob("*.csv"))
    files += sorted((raw_dir / "Normal Road (No Annotation)").rglob("*.csv"))
    files = [f for f in files if f.name not in SKIP]
    parts = [load_file(f, rule) for f in files]
    ids = [p["session_id"].iloc[0] for p in parts]
    assert len(ids) == len(set(ids)), "duplicate session ids"
    df = pd.concat(parts, ignore_index=True)
    return df.dropna(subset=["label"]).reset_index(drop=True)


def main() -> None:
    rule = sys.argv[sys.argv.index("--rule") + 1] if "--rule" in sys.argv else "press"
    out = OUT if rule == "press" else OUT.with_name(f"roadsens_{rule}.parquet")  # never overwrite the default
    df = load(rule=rule)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    print(f"saved {out} (label rule: {rule})")
    print(f"rows: {len(df):,}   sessions: {df.session_id.nunique()}")
    print("label counts:", df.label.value_counts().to_dict())
    print("NaN %:", (df.isna().mean() * 100).round(2)[lambda s: s > 0].to_dict() or "none")
    print("speed km/h  min/median/max:", df.speed.min().round(1), df.speed.median().round(1), df.speed.max().round(1))
    per = df.groupby("session_id").label.agg(lambda s: s.value_counts().to_dict())
    print("sessions with a pothole:", int(df[df.label == "pothole"].session_id.nunique()))
    print(per.head(5).to_string())


if __name__ == "__main__":
    sys.exit(main())
