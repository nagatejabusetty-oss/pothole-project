"""Phase 2b: measure the SHIPPED file (rf_nospeed.joblib) with the rule the backend will really use.

Only sessions the shipped file never saw (test split of data_split.split_masks), continuous windows,
event / quiet / bump zones as in research_label_rule.py. Rule written first in docs/DECISIONS_LOG.md.
Run from ai/:  python research_operating_point.py
"""
import json

import numpy as np

from data_split import load_all, split_masks
from features import CLASSES
from predict import load_model
from research_label_rule import REPORTS, continuous_windows, files_list, make_zones, session_id

POT = CLASSES.index("pothole")
MAX_QUIET_FA = 0.15


def main() -> None:
    table, _ = load_all()
    _, test = split_masks(table)
    test_sessions = set(table.loc[test & (table["source"] == "roadsens").to_numpy(), "session_id"])
    files = [f for f in files_list() if session_id(f) in test_sessions]
    ev, runs = continuous_windows(files)
    zones = make_zones(ev, runs)

    bundle = load_model()
    proba = bundle["model"].predict_proba(ev[bundle["features"]])
    classes = list(bundle["model"].classes_)
    p_pot = proba[:, classes.index(POT)]
    thr = json.load(open(REPORTS / "label_rule_results.json"))["results"]["press|nospeed"]["threshold"]

    argmax_pot = proba.argmax(axis=1) == classes.index(POT)
    thr_pot = p_pot >= thr  # pothole if P >= threshold (else best of the other two classes)
    rules = {"argmax": argmax_pot, f"threshold {thr:.3f}": thr_pot}

    out = {"test_sessions": len(test_sessions), "threshold": thr,
           "n_zones": zones["kind"].value_counts().to_dict(), "rules": {}}
    for name, flag in rules.items():
        z = zones["idx"].map(lambda i: bool(flag[i].any()))
        rate = lambda k: float(z[zones["kind"] == k].mean())
        out["rules"][name] = {"pothole_events_flagged": round(rate("pothole"), 3),
                              "quiet_zones_flagged": round(rate("null"), 3),
                              "bumps_flagged": round(rate("bump"), 3),
                              "n_pothole_events_flagged": int(z[zones["kind"] == "pothole"].sum())}
    a, t = out["rules"]["argmax"], out["rules"][f"threshold {thr:.3f}"]
    use_threshold = (t["n_pothole_events_flagged"] > a["n_pothole_events_flagged"]
                     and t["quiet_zones_flagged"] <= MAX_QUIET_FA)
    out["decision"] = "threshold" if use_threshold else "argmax"
    out["note"] = "single split, shipped file, sessions it never saw; small n"
    (REPORTS / "operating_point.json").write_text(json.dumps(out, indent=2))
    n = out["n_zones"]
    lines = [f"Shipped file `rf_nospeed.joblib`, {len(test_sessions)} unseen RoadSens sessions "
             f"(pothole events {n.get('pothole')}, quiet zones {n.get('null')}, bump zones {n.get('bump')}). Single split.", "",
             "| rule | pothole events flagged | quiet zones flagged (false alarms) | bumps flagged |", "|---|---|---|---|"]
    for name, r in out["rules"].items():
        lines.append(f"| {name} | {r['pothole_events_flagged']} ({r['n_pothole_events_flagged']} events) | "
                     f"{r['quiet_zones_flagged']} | {r['bumps_flagged']} |")
    lines.append(f"\nRule result: **{out['decision']}**")
    (REPORTS / "operating_point.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
