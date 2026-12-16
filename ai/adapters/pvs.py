"""PVS (Kaggle) -> common format parquet. Dashboard sensor only.

Run from the ai/ folder:  python -m adapters.pvs

Units found by checking the data (see ai/reports/pvs_unit_check.md):
- accel: already m/s^2 and INCLUDES gravity (az ~ 9.7 at rest)  -> subtract gravity
- gyro:  deg/s  -> convert to rad/s
- speed: m/s    -> convert to km/h (my GPS speed / raw speed = 3.61)
- labels: no pothole in PVS. bump = either speed_bump column, else normal.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data/raw/pvs"
OUT = ROOT / "data/processed/pvs.parquet"

GRAVITY_WINDOW = 200  # 2 s at 100 Hz, centred (5 s gave the same bump peaks)
COLS = ["time", "ax", "ay", "az", "gx", "gy", "gz", "grav_x", "grav_y", "grav_z",
        "lat", "lon", "speed", "label", "session_id", "source"]
SENSOR_COLS = ["timestamp",
               "acc_x_dashboard", "acc_y_dashboard", "acc_z_dashboard",
               "gyro_x_dashboard", "gyro_y_dashboard", "gyro_z_dashboard",
               "latitude", "longitude", "speed"]
BUMP_COLS = ["speed_bump_asphalt", "speed_bump_cobblestone"]


def load_ride(folder: Path) -> pd.DataFrame:
    s = pd.read_csv(folder / "dataset_gps_mpu_left.csv", usecols=SENSOR_COLS)
    lab = pd.read_csv(folder / "dataset_labels.csv", usecols=BUMP_COLS + ["no_speed_bump"])
    assert len(s) == len(lab), f"{folder.name}: sensor and label rows differ"
    one_hot = lab[BUMP_COLS + ["no_speed_bump"]].sum(axis=1)
    # Labels are one-hot except for a few rows at bump edges (3 of ~1.1M). Bump wins.
    assert (one_hot >= 1).all(), f"{folder.name}: row with no label"
    assert (one_hot > 1).mean() < 1e-4, f"{folder.name}: too many overlapping labels"

    acc = s[["acc_x_dashboard", "acc_y_dashboard", "acc_z_dashboard"]]
    grav = acc.rolling(GRAVITY_WINDOW, center=True, min_periods=1).mean()
    clean = acc.to_numpy() - grav.to_numpy()
    gyro = np.radians(s[["gyro_x_dashboard", "gyro_y_dashboard", "gyro_z_dashboard"]].to_numpy())

    out = pd.DataFrame({
        "time": s["timestamp"] - s["timestamp"].iloc[0],
        "ax": clean[:, 0], "ay": clean[:, 1], "az": clean[:, 2],
        "gx": gyro[:, 0], "gy": gyro[:, 1], "gz": gyro[:, 2],
        "grav_x": grav.iloc[:, 0], "grav_y": grav.iloc[:, 1], "grav_z": grav.iloc[:, 2],
        "lat": s["latitude"], "lon": s["longitude"],
        "speed": s["speed"] * 3.6,  # m/s -> km/h
        "label": np.where(lab[BUMP_COLS].sum(axis=1) > 0, "bump", "normal"),
        "session_id": "pvs_" + folder.name.split()[-1],
        "source": "pvs",
    })
    return out[COLS]


def load(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    folders = sorted(raw_dir.glob("PVS *"), key=lambda p: int(p.name.split()[-1]))
    return pd.concat([load_ride(f) for f in folders], ignore_index=True)


def main() -> None:
    df = load()
    assert list(df.columns) == COLS
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"saved {OUT}")
    print(f"rows: {len(df):,}   sessions: {df.session_id.nunique()}")
    print("label counts:", df.label.value_counts().to_dict())
    print("NaN %:", (df.isna().mean() * 100).round(2)[lambda s: s > 0].to_dict() or "none")
    print("speed km/h  min/median/max:", df.speed.min().round(1), df.speed.median().round(1), df.speed.max().round(1))
    print(df.groupby("session_id").label.agg(lambda s: s.value_counts().to_dict()).to_string())


if __name__ == "__main__":
    sys.exit(main())
