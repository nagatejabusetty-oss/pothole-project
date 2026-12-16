"""Common-format parquet -> windows (features table + CNN channels).

Run from ai/:  python make_windows.py
Output (not in git): data/processed/windows_<source>.parquet and windows_<source>.npy
"""
from pathlib import Path

import numpy as np
import pandas as pd

from features import build_windows

PROCESSED = Path(__file__).resolve().parents[1] / "data/processed"


def load_windows(source: str):
    table = pd.read_parquet(PROCESSED / f"windows_{source}.parquet")
    chans = np.load(PROCESSED / f"windows_{source}.npy")
    return table, chans


def main() -> None:
    for source in ("roadsens", "pvs"):
        df = pd.read_parquet(PROCESSED / f"{source}.parquet")
        table, chans = build_windows(df)
        table.to_parquet(PROCESSED / f"windows_{source}.parquet", index=False)
        np.save(PROCESSED / f"windows_{source}.npy", chans)
        print(f"{source}: {len(table):,} windows, channels {chans.shape}")
        print("  labels:", table.label.value_counts().to_dict())
        print("  speed NaN windows:", int(table.speed.isna().sum()))


if __name__ == "__main__":
    main()
