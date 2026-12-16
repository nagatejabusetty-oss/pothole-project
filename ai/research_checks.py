"""Checks 3b, 3c, 3d. Every number goes to ai/reports/research_checks.json.

3b speed shortcut : RF with vs without speed features, plus speed per class / source.
3c source shortcut: can a model tell RoadSens windows from PVS windows?
3d score noise    : 5-fold GroupKFold over RoadSens sessions (mean +- std).

Run from ai/:  python research_checks.py
"""
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold, cross_val_predict

from data_split import PVS_TRAIN, SEED, feature_set, load_all, roadsens_group_folds, usable
from features import CLASSES, FEATURES

REPORTS = Path(__file__).resolve().parent / "reports"
POT = CLASSES.index("pothole")


def rf() -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=300, class_weight="balanced", random_state=SEED, n_jobs=-1)


def pothole_scores(model, X, y) -> dict:
    pred = model.predict(X)
    tp = int(((pred == POT) & (y == POT)).sum())
    out = {"recall": tp / max((y == POT).sum(), 1), "precision": tp / max((pred == POT).sum(), 1)}
    if (y == POT).any():
        out["avg_precision"] = float(average_precision_score(y == POT, model.predict_proba(X)[:, POT]))
    return out


def speed_stats(table) -> dict:
    s = table[table["speed"].notna()]
    q = lambda x: [round(float(v), 1) for v in np.percentile(x, [10, 50, 90])]
    out = {f"{src}/{lab}": q(g["speed"]) for (src, lab), g in s.groupby(["source", "label"])}
    return {"speed_km_h_p10_p50_p90": out}


def fold_scores(table, variant: str) -> dict:
    """Train on RoadSens train fold + PVS sessions 1-6, test on RoadSens test fold + PVS 7-9."""
    feats = feature_set(variant)
    ok = usable(table, variant)
    pvs_tr = (table["source"] == "pvs") & table["session_id"].isin(PVS_TRAIN) & ok
    pvs_te = (table["source"] == "pvs") & ~table["session_id"].isin(PVS_TRAIN) & ok
    rows, importances = [], []
    for tr, te in roadsens_group_folds(table):
        tr = tr[ok[tr]]
        te = te[ok[te]]
        idx = np.r_[tr, np.flatnonzero(pvs_tr)]
        model = rf().fit(table.loc[idx, feats], table.loc[idx, "y"])
        s = pothole_scores(model, table.loc[te, feats], table.loc[te, "y"].to_numpy())
        pv = model.predict(table.loc[pvs_te, feats])
        s["pvs_false_pothole_rate"] = float((pv == POT).mean())
        s["n_pothole_test"] = int((table.loc[te, "y"] == POT).sum())
        rows.append(s)
        importances.append(model.feature_importances_)
    summary = {k: {"mean": round(float(np.mean([r[k] for r in rows])), 3),
                   "std": round(float(np.std([r[k] for r in rows])), 3)} for k in rows[0] if k != "n_pothole_test"}
    summary["pothole_windows_per_fold"] = [r["n_pothole_test"] for r in rows]
    summary["feature_importance"] = {f: round(float(v), 3) for f, v in zip(feats, np.mean(importances, axis=0))}
    return summary


def source_shortcut(table) -> dict:
    out = {}
    groups = table["session_id"]
    for name, feats in (("without_speed_features", feature_set("nospeed")), ("with_speed_features", FEATURES)):
        ok = usable(table, "speed")
        t = table[ok]
        pred = cross_val_predict(rf(), t[feats], (t["source"] == "pvs").astype(int),
                                 groups=t["session_id"], cv=GroupKFold(n_splits=5))
        out[name] = {"accuracy_roadsens_vs_pvs": round(float((pred == (t["source"] == "pvs")).mean()), 4),
                     "share_pvs": round(float((t["source"] == "pvs").mean()), 4)}
    return out


def main() -> None:
    table, _ = load_all()
    result = {
        "3b_speed_shortcut": {
            "speed_distribution": speed_stats(table),
            "5fold_with_speed": fold_scores(table, "speed"),
            "5fold_without_speed": fold_scores(table, "nospeed"),
        },
        "3c_source_shortcut": source_shortcut(table),
        "note": "5-fold = GroupKFold over RoadSens sessions; PVS sessions 1-6 always in train, 7-9 give false-pothole rate.",
    }
    (REPORTS / "research_checks.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
