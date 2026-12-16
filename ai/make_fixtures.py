"""Write ai/fixtures/windows.json: a few real 2-sec windows + what predict_window returns for them.

The backend team has no data/ folder, so they test against this file. `expected` is the output of
the shipped model at generation time (a regression check, NOT a claim that the model is right).
Run from ai/ (needs data/):  python make_fixtures.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from data_split import load_all, split_masks
from features import SAMPLE_COLS, WIN
from make_windows import PROCESSED
from predict import load_model, predict_window

OUT = Path(__file__).resolve().parent / "fixtures/windows.json"


def raw_window(row: pd.Series) -> dict:
    df = pd.read_parquet(PROCESSED / f"{row['source']}.parquet")
    g = df[df["session_id"] == row["session_id"]].sort_values("time")
    start = int(np.searchsorted(g["time"].to_numpy(), row["t_centre"])) - WIN // 2
    chunk = g.iloc[start:start + WIN]
    return {k: [round(float(v), 6) for v in chunk[k]] for k in SAMPLE_COLS}


def main() -> None:
    table, _ = load_all()
    _, test = split_masks(table)
    t = table[test & table["speed"].notna().to_numpy()]
    bundle = load_model()
    proba = bundle["model"].predict_proba(t[bundle["features"]])
    t = t.assign(p_pot=proba[:, list(bundle["model"].classes_).index(2)])
    picks = {
        "pothole": t[(t.label == "pothole") & (t.source == "roadsens")].nlargest(1, "p_pot").iloc[0],
        "bump": t[(t.label == "bump") & (t.source == "roadsens")].nlargest(1, "vert_peak").iloc[0],
        "normal": t[(t.label == "normal") & (t.source == "roadsens")].nsmallest(1, "vert_peak").iloc[0],
    }
    out = []
    for name, row in picks.items():
        samples = raw_window(row)
        lat, lon = float(row["lat"]), float(row["lon"])
        out.append({"name": name, "true_label": row["label"], "source_session": row["session_id"],
                    "samples": samples, "lat": lat, "lon": lon, "expected": predict_window(samples, lat, lon)})
        print(name, "->", out[-1]["expected"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out))
    print(f"saved {OUT} ({OUT.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
