"""Check 3a: where is the biggest jolt compared with the annotator's button press?

For every labelled run in the raw RoadSens files, find the time of the largest vertical jolt
in [-3 s, +5 s] around the run start. If most peaks come BEFORE the press (offset < 0),
the "label = start .. start+2 s" rule in CLAUDE.md misses the real jolt.

Run from ai/:  python research_label_timing.py
"""
import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from adapters.roadsens import RAW_DIR, SKIP
from features import split_vertical

REPORTS = Path(__file__).resolve().parent / "reports"
LO, HI = -3.0, 5.0


def peak_offsets(path: Path, kind: str):
    df = pd.read_csv(path).sort_values("seconds_elapsed").reset_index(drop=True)
    if "annotation_text" not in df.columns:
        return []
    t = df["seconds_elapsed"].to_numpy()
    acc = df[["accelerometer_x", "accelerometer_y", "accelerometer_z"]].to_numpy()
    grav = df[["gravity_x", "gravity_y", "gravity_z"]].to_numpy()
    vert = np.abs(split_vertical(acc, grav)[0])
    text = df["annotation_text"]
    run = text.ne(text.shift()).cumsum()
    out = []
    for _, g in text[text == kind].groupby(run[text == kind]):
        start, end = t[g.index[0]], t[g.index[-1]]
        m = (t >= start + LO) & (t <= start + HI)
        if m.sum() > 100:
            peak = float(t[m][np.argmax(vert[m])] - start)
            out.append((peak, float(end - start)))
    return out


def main() -> None:
    files = [f for f in sorted((RAW_DIR / "Road Anomalies").rglob("*.csv")) if f.name not in SKIP]
    raw = {k: np.array([o for f in files for o in peak_offsets(f, k)]) for k in ("Pothole", "Bump")}
    res = {k: v[:, 0] for k, v in raw.items()}
    summary = {}
    for k, v in res.items():
        length = raw[k][:, 1]
        summary[k] = {
            "n_runs": int(len(v)),
            "median_offset_s": round(float(np.median(v)), 2),
            "share_before_press": round(float((v < 0).mean()), 3),
            "share_in_first_2s": round(float(((v >= 0) & (v < 2)).mean()), 3),
            "share_after_2s": round(float((v >= 2).mean()), 3),
            "share_inside_whole_span": round(float(((v >= 0) & (v <= length)).mean()), 3),
            "chance_inside_whole_span": round(float(np.clip(length, 0, HI).mean() / (HI - LO)), 3),
            "chance_first_2s": round(2 / (HI - LO), 3),
            "median_span_length_s": round(float(np.median(length)), 2),
        }
    summary["note"] = "offset = time of peak |vert| minus run start. Window searched: -3..+5 s."
    (REPORTS / "label_timing.json").write_text(json.dumps(summary, indent=2))
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.hist(res["Pothole"], bins=np.arange(LO, HI + 0.5, 0.5), alpha=0.7, label="Pothole")
    ax.hist(res["Bump"], bins=np.arange(LO, HI + 0.5, 0.5), alpha=0.5, label="Bump")
    ax.axvspan(0, 2, color="green", alpha=0.1, label="kept as label (0-2 s)")
    ax.set_xlabel("peak time minus button press (s)")
    ax.set_ylabel("runs")
    ax.legend()
    fig.tight_layout()
    fig.savefig(REPORTS / "label_timing.png", dpi=120)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
