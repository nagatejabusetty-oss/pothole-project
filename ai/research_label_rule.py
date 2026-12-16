"""Label rule experiment: "press" (press + 2 s) vs "peak" (jolt-centred). Plan: reports/label_rule_plan.md

Fair, event-level test:
- same 5 session folds for both rules, test windows built from continuous raw files (no label rule),
- event score = best P(pothole) in a zone around the press; null zones scored the same way,
- recall at the threshold where 10% of null zones are false alarms,
- paired session bootstrap (1000 resamples, seed 42) for the difference.

Run from ai/ (needs  python -m adapters.roadsens --rule peak  first):  python research_label_rule.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import roc_auc_score

from adapters.roadsens import RAW_DIR, SKIP, annotation_runs, load_file
from data_split import PVS_TRAIN, SEED, feature_set
from features import CLASSES, SAMPLE_COLS, WIN, build_windows, compute_features
from make_windows import load_windows

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "reports"
PROCESSED = HERE.parent / "data/processed"
POT = CLASSES.index("pothole")
EVAL_STEP = 25            # 0.25 s
ZONE_BEFORE, ZONE_AFTER = 1.0, 5.0   # event zone: [press - 1 s, min(end, press + 5 s)]
NULL_LEN, NULL_FREE = 5.0, 3.0       # null zone length; no annotation within 3 s of it
TARGET_FA = 0.10
N_BOOT = 1000
RULES = ("press", "peak")
VARIANTS = ("speed", "nospeed")


def session_id(path: Path) -> str:
    return "rs_" + path.stem.split(" ")[0]


def files_list() -> list:
    files = sorted((RAW_DIR / "Road Anomalies").rglob("*.csv")) + sorted((RAW_DIR / "Normal Road (No Annotation)").rglob("*.csv"))
    return [f for f in files if f.name not in SKIP]


def make_folds(sessions: list) -> dict:
    order = np.random.RandomState(SEED).permutation(sorted(sessions))
    return {s: i % 5 for i, s in enumerate(order)}


def continuous_windows(files: list):
    """Windows over the full raw files (0.25 s step), plus the annotated runs per session."""
    parts, runs = [], {}
    for f in files:
        df = load_file(f, label=False)
        sid = df["session_id"].iloc[0]
        runs[sid] = annotation_runs(f)
        w = {k: sliding_window_view(df[k].to_numpy(float), WIN)[::EVAL_STEP] for k in SAMPLE_COLS}
        feats = compute_features(w)
        feats.insert(0, "t_centre", df["time"].to_numpy()[np.arange(0, len(df) - WIN + 1, EVAL_STEP) + WIN // 2])
        feats.insert(0, "session_id", sid)
        parts.append(feats)
    return pd.concat(parts, ignore_index=True), runs


def make_zones(ev: pd.DataFrame, runs: dict) -> pd.DataFrame:
    """Event zones (pothole / bump) and null zones. Each zone = list of eval-window row numbers."""
    rows = []
    for sid, g in ev.groupby("session_id"):
        t = g["t_centre"].to_numpy()
        idx = g.index.to_numpy()
        r = runs[sid]
        for kind, start, end in r:
            lo, hi = start - ZONE_BEFORE, min(end, start + ZONE_AFTER)
            m = (t >= lo) & (t <= hi)
            if m.any():
                rows.append({"session_id": sid, "kind": kind, "idx": idx[m]})
        a = t.min()
        while a + NULL_LEN <= t.max():
            free = all(end < a - NULL_FREE or start > a + NULL_LEN + NULL_FREE for _, start, end in r)
            m = (t >= a) & (t <= a + NULL_LEN)
            if free and m.any():
                rows.append({"session_id": sid, "kind": "null", "idx": idx[m]})
            a += NULL_LEN
    return pd.DataFrame(rows)


def recall_at_fa(events: np.ndarray, nulls: np.ndarray, bumps: np.ndarray) -> dict:
    thr = np.quantile(nulls, 1 - TARGET_FA)
    out = {"threshold": float(thr), "pothole_recall": float((events > thr).mean()),
           "bump_flagged": float((bumps > thr).mean()) if len(bumps) else None}
    out["auc_events_vs_null"] = float(roc_auc_score(np.r_[np.ones(len(events)), np.zeros(len(nulls))],
                                                    np.r_[events, nulls]))
    return out


def rf() -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=300, class_weight="balanced", random_state=SEED, n_jobs=-1)


def main() -> None:
    files = files_list()
    sessions = [session_id(f) for f in files]
    folds = make_folds(sessions)
    (REPORTS / "label_rule_folds.json").write_text(json.dumps(folds, indent=1, sort_keys=True))

    ev, runs = continuous_windows(files)
    ev["fold"] = ev["session_id"].map(folds)
    zones = make_zones(ev, runs)
    zones["fold"] = zones["session_id"].map(folds)
    print("eval windows:", len(ev), "| zones:", zones["kind"].value_counts().to_dict())
    n_events_total = sum(1 for r in runs.values() for k, *_ in r if k == "pothole")
    print("pothole runs in raw files:", n_events_total)

    # training windows per rule (RoadSens) + PVS sessions 1-6 (same for both rules)
    pvs = load_windows("pvs")[0]
    pvs = pvs[pvs["session_id"].isin(PVS_TRAIN)]
    train_tables = {}
    for rule in RULES:
        name = "roadsens" if rule == "press" else "roadsens_peak"
        t, _ = build_windows(pd.read_parquet(PROCESSED / f"{name}.parquet"))
        train_tables[rule] = t
        print(f"rule {rule}: {len(t)} train windows, labels {t.label.value_counts().to_dict()}")
    for t in list(train_tables.values()) + [pvs]:
        t["y"] = t["label"].map({c: i for i, c in enumerate(CLASSES)})

    # out-of-fold scores: score[(rule, variant)][eval window] = P(pothole)
    score = {(r, v): np.full(len(ev), np.nan) for r in RULES for v in VARIANTS}
    for fold in range(5):
        test_sessions = {s for s, f in folds.items() if f == fold}
        for rule in RULES:
            tr = train_tables[rule]
            tr = tr[~tr["session_id"].isin(test_sessions)]
            for variant in VARIANTS:
                feats = feature_set(variant)
                data = pd.concat([tr, pvs], ignore_index=True)
                if variant == "speed":
                    data = data[data["speed"].notna()]
                model = rf().fit(data[feats], data["y"])
                col = list(model.classes_).index(POT)
                m = (ev["fold"] == fold).to_numpy()
                if variant == "speed":
                    m = m & ev["speed"].notna().to_numpy()
                score[(rule, variant)][m] = model.predict_proba(ev.loc[m, feats])[:, col]
        print(f"fold {fold} done")
    for v in VARIANTS:  # baseline: vert_peak alone, same windows as the speed / nospeed models
        b = ev["vert_peak"].to_numpy(float).copy()
        if v == "speed":
            b[ev["speed"].isna().to_numpy()] = np.nan
        score[("baseline", v)] = b

    # zone scores
    def zone_scores(key) -> pd.Series:
        s = score[key]
        return zones["idx"].map(lambda i: np.nanmax(s[i]) if np.isfinite(s[i]).any() else np.nan)

    results, per_session = {}, {}
    for key in score:
        zs = zone_scores(key)
        ok = zs.notna()
        z = zones[ok].assign(score=zs[ok])
        per_session[key] = {sid: {k: g.loc[g["kind"] == k, "score"].to_numpy() for k in ("pothole", "bump", "null")}
                            for sid, g in z.groupby("session_id")}
        get = lambda k: z.loc[z["kind"] == k, "score"].to_numpy()
        res = recall_at_fa(get("pothole"), get("null"), get("bump"))
        res.update({"n_pothole_events": int(len(get("pothole"))), "n_null_zones": int(len(get("null")))})
        results["|".join(key)] = res

    # paired session bootstrap
    rng = np.random.RandomState(SEED)
    all_sessions = sorted(set(zones["session_id"]))
    draws = [rng.choice(all_sessions, size=len(all_sessions), replace=True) for _ in range(N_BOOT)]

    def boot_recall(key, draw) -> float:
        ps = per_session[key]
        cat = lambda k: np.concatenate([ps[s][k] for s in draw if s in ps] or [np.array([])])
        ev_s, nu_s = cat("pothole"), cat("null")
        if len(ev_s) == 0 or len(nu_s) == 0:
            return np.nan
        return float((ev_s > np.quantile(nu_s, 1 - TARGET_FA)).mean())

    boot = {k: np.array([boot_recall(k, d) for d in draws]) for k in score}
    ci = lambda a: [round(float(x), 3) for x in np.nanpercentile(a, [2.5, 97.5])]
    for key in score:
        results["|".join(key)]["recall_ci95"] = ci(boot[key])
    decision = {}
    for v in VARIANTS:
        diff = boot[("peak", v)] - boot[("press", v)]
        decision[v] = {"diff_recall_peak_minus_press": round(float(np.nanmean(diff)), 3),
                       "ci95": ci(diff), "peak_wins": bool(np.nanpercentile(diff, 2.5) > 0)}
    adopt = all(d["peak_wins"] for d in decision.values())
    out = {"results": results, "decision": decision, "adopt_peak": adopt,
           "note": "event level, 10% null-zone false alarms; NOT comparable with window-level summary.md"}
    (REPORTS / "label_rule_results.json").write_text(json.dumps(out, indent=2))

    lines = ["| model | feature set | pothole recall @10% null FA | 95% CI | AUC | bump zones flagged |", "|---|---|---|---|---|---|"]
    for key in score:
        r = results["|".join(key)]
        lines.append(f"| {key[0]} | {key[1]} | {r['pothole_recall']:.3f} | {r['recall_ci95']} | "
                     f"{r['auc_events_vs_null']:.3f} | {r['bump_flagged']:.3f} |")
    lines += ["", f"Pothole events scored: {results['press|speed']['n_pothole_events']} (speed) / "
                  f"{results['press|nospeed']['n_pothole_events']} (nospeed) of {n_events_total}; "
                  f"null zones: {results['press|nospeed']['n_null_zones']}.", "",
              "Paired difference peak - press (recall):"]
    for v, d in decision.items():
        lines.append(f"- {v}: {d['diff_recall_peak_minus_press']:+.3f}, 95% CI {d['ci95']} -> "
                     f"{'peak wins' if d['peak_wins'] else 'no clear win'}")
    lines.append(f"\nDecision rule (both feature sets must win): **{'ADOPT peak' if adopt else 'KEEP press'}**")
    (REPORTS / "label_rule_results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
