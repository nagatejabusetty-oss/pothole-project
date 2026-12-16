"""Phase 1 check: does the speed model still flag potholes when the vehicle is fast?

Rule (written first in docs/DECISIONS_LOG.md): if the speed model's flag rate at 60 km/h OR at
80 km/h is below half of its flag rate at the real speed, ship the no-speed model.

Out-of-fold scores, same folds / zones as research_label_rule.py. The 10%-quiet-zone threshold is
fixed from the REAL-speed scores, then speed is set to a constant for every window.
Run from ai/:  python research_speed_sweep.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from data_split import PVS_TRAIN, feature_set
from features import CLASSES, MIN_SPEED, build_windows
from make_windows import load_windows
from research_label_rule import (POT, PROCESSED, REPORTS, TARGET_FA, continuous_windows, files_list, make_folds,
                                 make_zones, rf, session_id)

SCENARIOS = ["real", "own_mean_const", 40, 60, 80]


def with_speed(ev: pd.DataFrame, scenario) -> pd.DataFrame:
    """Same windows, speed features recomputed for a constant speed (exact formulas of features.py)."""
    out = ev.copy()
    if scenario == "real":
        return out
    const = out["speed"] if scenario == "own_mean_const" else float(scenario)
    out["speed"] = const
    out["speed_drop"] = 0.0
    out["jolt_over_speed"] = out["vert_peak"] / np.maximum(out["speed"], MIN_SPEED)
    return out


def main() -> None:
    files = files_list()
    folds = make_folds([session_id(f) for f in files])
    ev, runs = continuous_windows(files)
    ev["fold"] = ev["session_id"].map(folds)
    zones = make_zones(ev, runs)

    train, _ = build_windows(pd.read_parquet(PROCESSED / "roadsens.parquet"))
    pvs = load_windows("pvs")[0]
    pvs = pvs[pvs["session_id"].isin(PVS_TRAIN)]
    for t in (train, pvs):
        t["y"] = t["label"].map({c: i for i, c in enumerate(CLASSES)})

    scored = ev["speed"].notna().to_numpy()
    feats_speed, feats_nospeed = feature_set("speed"), feature_set("nospeed")
    score = {s: np.full(len(ev), np.nan) for s in SCENARIOS}
    score["nospeed_model"] = np.full(len(ev), np.nan)
    for fold in range(5):
        test_sessions = {s for s, f in folds.items() if f == fold}
        tr = pd.concat([train[~train["session_id"].isin(test_sessions)], pvs], ignore_index=True)
        m_fold = (ev["fold"] == fold).to_numpy()
        m = m_fold & scored
        model = rf().fit(tr[tr["speed"].notna()][feats_speed], tr[tr["speed"].notna()]["y"])
        col = list(model.classes_).index(POT)
        for s in SCENARIOS:
            score[s][m] = model.predict_proba(with_speed(ev[m], s)[feats_speed])[:, col]
        nm = rf().fit(tr[feats_nospeed], tr["y"])
        score["nospeed_model"][m] = nm.predict_proba(ev.loc[m, feats_nospeed])[:, list(nm.classes_).index(POT)]
        print(f"fold {fold} done")

    def zone_scores(s) -> pd.Series:
        return zones["idx"].map(lambda i: np.nanmax(score[s][i]) if np.isfinite(score[s][i]).any() else np.nan)

    zs = {s: zone_scores(s) for s in score}
    kinds = zones["kind"]
    thr = {m: float(np.quantile(zs[ref][(kinds == "null") & zs[ref].notna()], 1 - TARGET_FA))
           for m, ref in (("speed_model", "real"), ("nospeed_model", "nospeed_model"))}
    rows = {}
    for s in SCENARIOS + ["nospeed_model"]:
        t = thr["nospeed_model" if s == "nospeed_model" else "speed_model"]
        z = zs[s]
        ok = z.notna()
        rate = lambda k: float((z[ok & (kinds == k)] > t).mean())
        rows[str(s)] = {"pothole_flagged": round(rate("pothole"), 3), "quiet_zones_flagged": round(rate("null"), 3),
                        "bumps_flagged": round(rate("bump"), 3), "n_pothole_events": int((ok & (kinds == "pothole")).sum())}
    base = rows["real"]["pothole_flagged"]
    low = {k: rows[k]["pothole_flagged"] for k in ("60", "80")}
    ship_nospeed = any(v < base / 2 for v in low.values())
    result = {"rows": rows, "fixed_threshold": thr, "flag_rate_real": base, "flag_rate_60_80": low,
              "rule": "ship no-speed if flag rate at 60 OR 80 km/h < half of real-speed rate",
              "ship": "no-speed" if ship_nospeed else "speed"}
    (REPORTS / "speed_sweep.json").write_text(json.dumps(result, indent=2))
    lines = ["| speed given to the speed model | potholes flagged | quiet zones flagged (false alarms) | bumps flagged |",
             "|---|---|---|---|"]
    for k, v in rows.items():
        name = {"real": "real speed", "own_mean_const": "own mean, speed drop = 0", "nospeed_model": "(no-speed model, for reference)"}.get(k, f"{k} km/h constant")
        lines.append(f"| {name} | {v['pothole_flagged']} | {v['quiet_zones_flagged']} | {v['bumps_flagged']} |")
    lines.append(f"\nRule result: flag rate real {base}, at 60 km/h {low['60']}, at 80 km/h {low['80']} -> ship **{result['ship']}**")
    (REPORTS / "speed_sweep.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
