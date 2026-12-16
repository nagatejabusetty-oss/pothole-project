"""Quick check: the /predict helper gives the same numbers as training.

Run from ai/:  python test_features.py
"""
import numpy as np
import pandas as pd

from data_split import load_all
from features import FEATURES, SAMPLE_COLS, WIN, features_from_window
from make_windows import PROCESSED


def test_matches_training() -> None:
    table, _ = load_all()
    for source in ("roadsens", "pvs"):
        df = pd.read_parquet(PROCESSED / f"{source}.parquet")
        win_rows = table[(table["source"] == source) & (table["label"] != "normal") & table["speed"].notna()]
        row = win_rows.iloc[len(win_rows) // 2]
        g = df[df["session_id"] == row["session_id"]].sort_values("time")
        start = int(np.searchsorted(g["time"].to_numpy(), row["t_centre"])) - WIN // 2
        chunk = g.iloc[start:start + WIN]
        got = features_from_window({k: chunk[k].tolist() for k in SAMPLE_COLS})
        np.testing.assert_allclose(got.iloc[0].to_numpy(), row[FEATURES].to_numpy(float), rtol=1e-6, atol=1e-6)
        print(f"{source}: helper == training row for {row['session_id']} at t={row['t_centre']:.1f}s  OK")


def test_bad_input() -> None:
    try:
        features_from_window({"ax": [0.0] * 10})
    except ValueError as e:
        print("bad input rejected:", e)
        return
    raise AssertionError("should have raised")


if __name__ == "__main__":
    test_matches_training()
    test_bad_input()
