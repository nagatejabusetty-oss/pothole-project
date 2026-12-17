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
- Cost: lower recall at the same false alarms on the same zones: 0.28 vs 0.45 (`speed_sweep.md`; small n, ranges likely overlap).
- Untested: the no-speed model at highway speed. Our data has no highway potholes, so this stays a claim we cannot prove.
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

### Phase 2b result: keep plain argmax (no threshold)
- Evidence: `ai/reports/operating_point.md` / `.json`. Shipped file, 21 sessions it never saw: 27 pothole events,
  32 quiet zones, 32 bump zones. Single split.
- argmax: 15 of 27 events found (56%), quiet-zone false alarms 22% (7 of 32), bumps flagged 41% (13 of 32).
- threshold 0.476: 9 of 27 events (33%), false alarms 12.5%, bumps 25%. It finds FEWER events, so the rule keeps argmax.
- `predict.py` unchanged. The honest numbers for the file the team calls are the argmax row above, NOT the older
  "1 in 3 at 10%" (that was 5 fold models at a tuned threshold). Do not quote the older number for the shipped file.
- Severity cut-offs now come from TRAIN sessions only (`reports/severity_levels.json`), as `ai.md` requires.
- Undo: add `POTHOLE_MIN_PROBA = 0.476` logic to `predict.py` if you prefer fewer false alarms over recall.

## Backend Phase 1: auth decisions (17 Dec)
- Errors: every error (also 422 validation and unknown routes) is `{"error": "..."}` via handlers in `app/errors.py`.
- No token -> 401 (FastAPI's default is 403): `HTTPBearer(auto_error=False)` and we raise 401 ourselves.
- JWT HS256, `sub` = user id as a string, `role` and `exp` inside. `JWT_SECRET` has NO default and must be
  >= 32 chars, else login fails with a clear error (a weak secret can never reach production by accident).
- Every request reads the user row: an inactive user is locked out at once, and the role is never taken
  from the token alone. One small indexed query per request: fine for this size.
- Emails stored lower-case (duplicate check ignores case). Passwords: bcrypt via pwdlib, cost 12 (tests use 4).
- Migrations: `001_init.sql` = all tables at once (from DB_SCHEMA.md); `002_seed_settings.sql` uses
  `ON CONFLICT DO NOTHING` so a rerun never undoes an admin's change. Tests re-seed settings after each test.

## Backend Phase 2: batch pipeline decisions (17 Dec)
- Upload: body read by hand (max 5 MB on the wire, max 25 MB after gzip, so a zip bomb fails) then pydantic.
  Save as `received`, reply 202, process in a FastAPI BackgroundTask. Raw samples are never stored.
- Retry safety: `(trip_id, seq)` UNIQUE + `INSERT ... ON CONFLICT DO NOTHING`; a retry returns the first row
  and is never processed again. Checked before the "trip ended" 409, so a late retry still gets its answer.
- Windows: 100 Hz grid by linear interpolation, 200 samples, step 25. A window is skipped if it covers a raw
  gap > 0.2 s. GPS: interpolated at the window centre; nearest fix must be within 5 s, else the window is dropped.
- Merge: one vehicle's pothole windows with centres <= `merge_gap_s` apart = one report (position / time / speed
  of the strongest window, max severity, max confidence). Batch edge: also merged into the vehicle's last
  report if <= `merge_gap_s` in time AND <= 15 m. A per-vehicle `pg_advisory_xact_lock` stops two batches of
  the same vehicle racing on this.
- Speed comes from GPS `speed_mps` (km/h = x 3.6). Bands: slow < 30, mid 30-60, fast > 60.
- Known limit: if a server dies mid-processing, the batch stays `received` (no re-queue). Fine for the PoC.
- Model cost: about 14 ms per window -> about 6.5 s for a full 2-minute batch, in the background.

## Backend Phase 3: clustering, status, lock decisions (17 Dec)
- Status changes ONLY via `services/status.py change_status(conn, ...)`: checks the move against `ALLOWED`
  (DB_SCHEMA.md flow), locks the row, sets `status_changed_at`, writes ONE `pothole_events` row, notifies.
  Bad move -> `StatusError("cannot go from X to Y")` (API: 409). Creating a pothole is not a status change.
- Lock scheme (no duplicate potholes across servers): grid cells of 0.001 deg (about 100 m). Each batch locks
  the 3 x 3 cells around EVERY report it will save, all at once, in sorted order, after the per-vehicle lock.
  Two reports within 15 m always share a cell, so they wait for each other. Fixed lock order = no deadlock.
  Proof: the 4-thread test makes 2+ potholes with the cell lock removed (5 of 5 runs) and 1 with it.
  Postgres refuses `FOR UPDATE` on a nearest-neighbour (`<->`) scan, so: find nearest id, then lock by id.
- Threshold: `detected` counts all distinct vehicles; `fixed`/`rejected` count only vehicles whose report
  `detected_at` is AFTER `status_changed_at` (a late upload of an old pass does not reopen).
- Stats count only unfiltered reports. Pothole position = centroid of its reports; level = level of avg severity.
- Growth: avg severity of the last 7 days vs before, same speed band, "now" = the new report's time.
  Level goes up -> `severity_grew` to admins, at most once per pothole per 7 days. Skipped for fixed / rejected.
- Notifications: admins get threshold_reached / reopened / confirmed / rejected / fixed; the assigned inspector
  gets repair_scheduled. The person who made the change is not notified.

## Backend Phase 4: workflow API decisions (17 Dec)
- Inspect / mark fixed: only the ASSIGNED inspector or an admin (other inspector -> 403). The status move is
  checked first, so a 409 saves no inspection row.
- Assign: only an active inspector (else 422), only while status is pending_inspection / reopened / confirmed /
  repair_scheduled (else 409). Assigning is not a status change (no event row), but notifies the inspector.
- Schedule repair: date must be today or later (422). Inspector gets `repair_scheduled`.
- `/potholes/nearby`: drivers get confirmed + repair_scheduled only; others every status. Max 500, nearest first.
- `/potholes?bbox=west,south,east,north` (same order as Leaflet `toBBoxString()`).
- Dashboard: by_level counts OPEN potholes only (not fixed / rejected). "Today" = Asia/Kolkata calendar day.
  avg_days_to_fix = for each `fixed` event, time since the latest pending_inspection / reopened event before it.
- Settings have type + range limits in `routers/admin.py`; `cluster_radius_m` max 50 m because the grid-cell
  lock (Phase 3) assumes the radius is much smaller than a 0.001 deg cell.

## Backend Phase 8: seed, simulator, e2e (17 Dec)
- `scripts/seed.py --password X` (no default password). Users by email (ON CONFLICT), OSM by osm_id; history is
  skipped if any `SEED-*` vehicle exists, so a second run adds nothing. All in ONE transaction.
- Seeded history goes through the REAL clustering / status code. 5 potholes on APPROXIMATE points near NH48
  (Sriperumbudur): growing (low -> high, all passes in the mid speed band), confirmed, repair_scheduled, fixed
  (event times backdated so "avg days to fix" is meaningful), detected; plus one detection today filtered by a
  demo speed bump. Everything `simulated = true`. Growth over weeks is SIMULATED.
- `data/osm_demo.geojson` is NOT real OSM data (negative osm_id). Replace with an Overpass export before demo claims.
- `simulator/simulate.py`: stdlib only; real fixture windows (normal, pothole, normal) as one gzip batch per trip;
  5xx / network error -> retry the SAME seq; polls until processed. Tested against a real uvicorn: 3 drivers -> 1
  pothole pending_inspection.
- `tests/e2e/test_e2e.py`: TestClient by default; `API_URL` + `E2E_ADMIN_EMAIL/PASSWORD` runs it against a server
  (Phase 9). Uses a random spot so a shared server's data does not interfere.
- Docker image checked locally: no `.env` inside, model loads with no version warning, migrate on start, /health ok.

## Frontend: A builds it (17 Dec)
- B could not finish the frontend, so A builds it with Claude Code on the Mac (same rules: `.claude/rules/frontend.md`,
  phases 0, 5, 6, 7 of BUILD_PLAN, test first).
- Tailwind 4: theme colours live in ONE `@theme` block in `src/index.css` (Tailwind 4 has no tailwind.config.js by
  default). Same idea as the rule: change a colour in one place.
- Exact versions in package.json; CI and Docker build with Node 22. The Linux (Alpine) Docker build was checked
  on day 1, so a Mac-only lockfile problem cannot surprise the AWS deploy.

## Frontend phases 5-7 (17 Dec)
- Map tiles: CARTO Dark Matter now answers "API KEY REQUIRED" (seen in a headless Chrome screenshot).
  Use free OpenStreetMap tiles + a CSS invert filter for the dark look. Credit "© OpenStreetMap contributors".
  For heavy production traffic use a tile provider with a key (OSM tile policy = light use only).
- Table vs cards (phone) is chosen in JS with matchMedia, so tests can check it (jsdom has no CSS).
- Admin / inspector / driver pages are lazy-loaded: login page JS is 89 kB gzip.
- Driver upload: gzip with CompressionStream (2-min batch ~1 MB JSON -> ~0.15 MB). Queue + next seq in
  localStorage per trip, so a reload never reuses or skips a seq. 4xx (not 401/408/429) = drop the batch
  (the server will never accept it); network / 5xx = keep and retry with the same seq.
- Driver warning uses the phone's own distance to each confirmed pothole (300 m), refreshed on every GPS fix;
  the nearby list is refetched every minute.
- Leaflet is replaced by a stub in unit tests; the real map was checked in headless Chrome.
