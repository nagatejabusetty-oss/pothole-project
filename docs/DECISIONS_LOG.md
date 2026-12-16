# Decisions log (AI part)

One entry per phase: what I decided, where the evidence is, how to undo it.
Written by Claude (AI part, Mac). The team can overrule any entry; see "Undo" in each.
`docs/DECISIONS_NEEDED.md` still holds the open questions about CLAUDE.md.

## Phase 1: speed features, yes or no (item 3)  [rule written BEFORE the run]
Question: does the model that uses speed still flag potholes when the vehicle is FAST?
Test (`ai/research_speed_sweep.py`): take the held-out (out-of-fold) pothole events and quiet
zones, set the speed of every window to a constant (own mean, 40, 60, 80 km/h), keep the
10%-quiet-zone threshold fixed, and count how many events are still flagged.
Rule: if the speed model's flag rate at 60 km/h OR at 80 km/h is below HALF of its flag rate at
the real speed, ship the no-speed model. Otherwise keep the speed model.
Not retraining on all data: the shipped file is exactly the file the reported numbers came from.

### Phase 1 result: ship the NO-SPEED model
- Evidence: `ai/reports/speed_sweep.md` / `.json`. At real speed the speed model flags 0.45 of pothole
  events. Give it a constant 40, 60 or 80 km/h and it flags **0.0** (also 0.0 of quiet zones and bumps).
  It learned "fast = no pothole" from our slow city data. A highway product cannot use that.
- Decision: default model = `ai/models/rf_nospeed.joblib` (7 features, no speed). Rule said ship no-speed.
- Side effect: notice item 7 (`speed_drop` needs 200 speed values) is GONE. The backend sends no speed at all.
- Cost: lower recall at the same false alarms (0.34 vs 0.45 in `label_rule_results.md`; ranges overlap).
- Speed is still useful for scaling severity (backend job, notice item 8).
- Undo: set `MODEL_FILE = "rf.joblib"` in `ai/predict.py` (needs 200 per-sample speeds then). Both files stay in git.

## Phase 2: one function for the backend
- Decision: `ai/predict.py` -> `predict_window(samples, lat, lon)` returns `{label, confidence, severity, lat, lon}`.
  Severity = raw peak vertical jolt (m/s^2). `severity_level()` gives low / medium / high
  (cut-offs = 33rd / 66th percentile of the 109 pothole windows, `ai/reports/severity_levels.json`).
- Shipped file named ONCE: `MODEL_FILE` in `ai/predict.py` (= `rf_nospeed.joblib`). Loaded relative to the file, so it works from `backend/`.
- Import path (tested from repo root, `backend/` and a temp folder, no torch, no `data/`):
  `sys.path.insert(0, "<repo>/ai"); from predict import predict_window`. `ai/` is NOT a package.
- Speed is optional input and ignored by the shipped model. `features_from_window` accepts a window with no `speed`.
- Fixtures: `ai/fixtures/windows.json` = 3 real windows (pothole, bump, normal) + expected outputs. The pothole
  one is the MOST confident test window (demo case, not typical). The bump window is predicted `normal`
  (a miss, kept on purpose). `expected` is a regression check, not proof the model is right.
- Evidence: `python ai/test_predict.py` (needs no data). Undo: delete `predict.py`, `fixtures/`, `test_predict.py`.

## Phase 3: clean-up
- Removed `fastapi`, `uvicorn`, `pydantic` from `ai/requirements.txt` (they belong to the backend).
- Removed bike sections from the `train-evaluate` and `dataset-adapter` skills. Left the `bike-data-merge`
  skill folder in place (unused; delete it if you never plan bike data).
- CNN: **not shipped.** It flags ~46% of non-potholes (`ai/reports/summary.md`). Kept in the repo for comparison.
- `.claude/rules/backend.md` said Node + Express; CLAUDE.md and AGENTS.md say FastAPI. Rewrote it to FastAPI so
  the Windows agent is not told two different things. Undo: `git revert` that commit / checkout the old file.

## Phase 4: handoff
- Written for the team in `docs/BACKEND_HANDOFF.md` (what to call, input keys, output, version pins, 7 warnings).
- Key points: call `predict_window`; no speed needed; severity is raw (compare in the same speed band);
  the OSM speed-bump filter is required; do not retrain on Windows.

## Phase 2b: argmax or threshold for the shipped file  [rule written BEFORE the run]
Problem found by review: the "0.34 of events at 10% false alarms" number came from 5 fold models at a tuned
P(pothole) threshold. The shipped `rf_nospeed.joblib` with plain argmax is a different decision rule, and its
only measured number is window recall 0.10 (2 of 20 windows). The numbers must describe what the team calls.
Test (`ai/research_operating_point.py`): only the sessions the shipped file NEVER saw (`split_masks` test set),
continuous windows, same event / quiet / bump zones as before, scored with `predict.load_model()`.
Threshold = the `press|nospeed` value saved in `ai/reports/label_rule_results.json` (set from quiet zones only,
no pothole labels used). Rule: pothole if P(pothole) >= threshold, else the best of the other two classes.
Rule: use the threshold if it flags MORE pothole events than argmax AND quiet-zone false alarms stay <= 15%.
Otherwise keep argmax. Single split, small n: report n for everything.
