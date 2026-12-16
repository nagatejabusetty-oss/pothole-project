"""RoadSens-4M -> common format parquet.

Run from the ai/ folder:  python -m adapters.roadsens
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from preprocess import speed_from_gps

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data/raw/roadsens/combined/Combined CSV with GIS and Weather Data"
OUT = ROOT / "data/processed/roadsens.parquet"

SKIP = {"99.csv"}  # broken file, no annotation column
KEEP_S = 2.0       # keep label only for the first 2 s of a labelled span
GAP_S = 2.0        # unlabelled rows count as normal only if > 2 s from any label
LABELS = {"Pothole": "pothole", "Bump": "bump"}

COLS = ["time", "ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z",
        "lat", "lon", "speed", "label", "session_id", "source"]
RENAME = {
    "accelerometer_x": "ax", "accelerometer_y": "ay", "accelerometer_z": "az",
    "gyroscope_x": "gx", "gyroscope_y": "gy", "gyroscope_z": "gz",
    "gravity_x": "grav_x", "gravity_y": "grav_y", "gravity_z": "grav_z",
    "location_latitude": "lat", "location_longitude": "lon",
}


def label_rows(t: np.ndarray, text: pd.Series) -> pd.Series:
    """Turn long annotation spans into clean per-row labels.

    - first KEEP_S seconds of a span -> pothole / bump
    - rest of the span               -> NaN (dropped later)
    - rows far (> GAP_S) from every span -> normal
    - rows near a span but unlabelled -> NaN (dropped later)
    """
    label = pd.Series(np.nan, index=text.index, dtype=object)
    has = text.notna().to_numpy()
    if not has.any():
        label[:] = "normal"
        return label
    run_id = (text.ne(text.shift())).cumsum()
    near = np.zeros(len(t), dtype=bool)
    for _, g in text[has].groupby(run_id[has]):
        pos = text.index.get_indexer(g.index)
        start, end = t[pos[0]], t[pos[-1]]
        label.iloc[pos[t[pos] < start + KEEP_S]] = LABELS[g.iloc[0]]
        near |= (t >= start - GAP_S) & (t <= end + GAP_S)
    label[~near] = "normal"
    return label


def load_file(path: Path) -> pd.DataFrame:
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
    out["label"] = label_rows(t, df["annotation_text"])
    out["session_id"] = "rs_" + path.stem.split(" ")[0]
    out["source"] = "roadsens"
    return out[COLS]


def load(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    files = sorted((raw_dir / "Road Anomalies").rglob("*.csv"))
    files += sorted((raw_dir / "Normal Road (No Annotation)").rglob("*.csv"))
    files = [f for f in files if f.name not in SKIP]
    parts = [load_file(f) for f in files]
    ids = [p["session_id"].iloc[0] for p in parts]
    assert len(ids) == len(set(ids)), "duplicate session ids"
    df = pd.concat(parts, ignore_index=True)
    return df.dropna(subset=["label"]).reset_index(drop=True)


def main() -> None:
    df = load()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"saved {OUT}")
    print(f"rows: {len(df):,}   sessions: {df.session_id.nunique()}")
    print("label counts:", df.label.value_counts().to_dict())
    print("NaN %:", (df.isna().mean() * 100).round(2)[lambda s: s > 0].to_dict() or "none")
    print("speed km/h  min/median/max:", df.speed.min().round(1), df.speed.median().round(1), df.speed.max().round(1))
    per = df.groupby("session_id").label.agg(lambda s: s.value_counts().to_dict())
    print("sessions with a pothole:", int(df[df.label == "pothole"].session_id.nunique()))
    print(per.head(5).to_string())


if __name__ == "__main__":
    sys.exit(main())
