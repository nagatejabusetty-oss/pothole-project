# Build plan: phases + tests (web app)

Build ONE phase at a time. A phase is done only when ALL its tests pass.
Do not start the next phase with failing tests. Bike / highway data is NOT part of this plan.
Progress is tracked in `docs/PROGRESS.md` (update it at the end of every phase).

## Testing rules (read first)

Why: tests tell you (and the AI) exactly WHAT broke and WHERE. A failing test name + message
must be enough to find the bug without reading the whole code.

1. **Test first.** For each item in a phase: write the test, see it fail, write the code, see it pass.
2. **Run tests after every change**, not only at the end:
   - backend: `cd backend; pytest -x -q` (stops at the first failure)
   - frontend: `cd frontend; npm test -- --run`
3. **Names say the behaviour**: `test_same_vehicle_three_times_does_not_reach_threshold`, not `test_1`.
4. **Messages say what was expected**: `assert p["status"] == "pending_inspection", f"3 vehicles should send it to inspection, got {p}"`.
5. **Never** delete, skip, or weaken a failing test to make it pass. If a test looks wrong, stop and ask.
6. **One behaviour per test.** Small tests. Use helper factories (`make_user`, `make_trip`,
   `upload_batch`) in `backend/tests/conftest.py`, not copy-paste.
7. **Real database in tests**: a separate `pothole_test` database in the same Docker container,
   tables rebuilt from the migrations at the start of the test run, data cleaned between tests.
   No mocking of the database. Mock only time and the network.
8. **Model in tests**: use the real `predict_window` with windows from `ai/fixtures/windows.json`
   (known pothole / bump / normal windows). Never retrain.
9. **When a test fails**: read the message, fix the CODE (not the test), run all tests again,
   then write in the commit what was wrong.
10. **Frontend**: Vitest + React Testing Library + jsdom. Test what the user sees
    (text, buttons, redirects), not internal state. Mock `fetch`, not components.
11. **CI**: `.github/workflows/ci.yml` runs backend tests (with a `postgis/postgis:16-3.4`
    service) and frontend tests on every push. A red CI = do not merge.
12. **Routes doc**: each new route gets its row + details block in `docs/API_ROUTES.md` in the
    same commit. `test_api_routes_doc.py` checks every route in the FastAPI app is listed there.
13. Commit at the end of each phase on its own branch: `backend/phase-2-ingest`, `frontend/phase-5-auth`.

## Phases

### Phase 0 - Setup (both)
Build: `docker compose up -d db`; FastAPI app with `GET /health`; `db/migrate.py`; pytest + conftest
with the test database; Vite + React + Tailwind (dark) app with one page; Vitest; CI workflow.
Tests:
- `GET /health` returns 200 `{"status": "ok"}`
- migrate runs twice without error (safe to run again); PostGIS extension exists
- `predict_window` loads and labels one fixture pothole window as `pothole`
- frontend: app renders the title
- `test_api_routes_doc.py`: every route in `app.routes` (except FastAPI's own /docs, /openapi.json)
  has a row in `docs/API_ROUTES.md`; fails with the list of missing routes

### Phase 1 - Database + auth + roles (backend)
Build: migration `001_init.sql` from `docs/DB_SCHEMA.md`, settings seed, register / login / me,
JWT, `require_role`, admin user management.
Tests:
- register makes a `driver`; duplicate email -> 409; weak / bad email -> 422
- login wrong password -> 401; right -> token; `/auth/me` with token -> user
- no token -> 401; driver calls an admin route -> 403; inactive user -> 401
- admin creates inspector; driver cannot create users
- password is stored hashed (never equal to the plain text)

### Phase 2 - Trips + batch upload + model pipeline (backend)
Build: vehicles, trips, `POST /trips/{id}/batches`, `services/ingest.py` steps 1-6.
Tests:
- resample 60 Hz input -> exactly 100 Hz; 120 s batch -> expected window count (step 0.25 s)
- batch with arrays of different length -> 422; body too big -> 413/422
- same `(trip, seq)` twice -> processed once, same answer
- driver cannot upload to another driver's trip -> 404
- batch built from a fixture pothole window -> 1 report with lat/lon from GPS
- two pothole windows 1 s apart from one vehicle -> ONE report
- pothole next to an OSM speed bump (< 25 m) -> report saved with `filtered_reason`, no pothole
- no GPS fix -> window dropped, batch still `processed`

### Phase 3 - Clustering + threshold + status + notifications (backend)
Build: `services/cluster.py`, `services/status.py`, `services/notify.py`, steps 7-11.
Tests:
- 2 reports 10 m apart -> same pothole; 30 m apart -> 2 potholes
- 3 different vehicles -> `pending_inspection` + notification to every admin
- same vehicle 3 times -> still `detected`
- threshold setting changed to 5 -> 3 vehicles stay `detected`
- every allowed status move works; every other move -> 409 and no `pothole_events` row
- each status change writes exactly one `pothole_events` row
- fixed pothole + 3 new vehicles after the fix -> `reopened`
- two batches processed at the same time for the same spot -> ONE pothole (lock works)

### Phase 4 - Inspector + admin + dashboard APIs (backend)
Build: assign, inspections, schedule repair, fixed, `GET /potholes/nearby`, `/potholes`,
`/potholes/{id}`, `/dashboard/summary`, notifications, settings.
Tests:
- admin assigns inspector -> inspector gets a notification and sees it in `/inspections/queue`
- assigned inspector says real -> `confirmed`; fake -> `rejected`; other inspector -> 403
- admin schedules repair -> `repair_scheduled`; inspector marks fixed -> `fixed`
- driver `/potholes/nearby` shows only confirmed + repair_scheduled
- dashboard: pothole 9 km away counted, 11 km away not counted; counts per status correct
- notification read -> unread count goes down; user cannot read another user's notification

### Phase 5 - Frontend base: auth + layouts (frontend)
Build: `api.js`, login / register pages, role-based routing, dark Tailwind layouts
(driver: bottom nav; admin: sidebar; inspector: both), loading / empty / error components.
Tests:
- login success sends driver to `/drive`, inspector to `/inspect`, admin to `/admin`
- 401 from any call -> back to `/login`, token removed
- driver opening `/admin` is sent away
- api.js adds `Authorization` header and uses `VITE_API_URL`

### Phase 6 - Admin + inspector pages (frontend)
Build: dashboard cards, map + table, pothole detail with chart and history, assign / schedule /
fixed actions, inspection queue + real/fake form, notifications bell, users, settings.
Tests:
- dashboard shows the numbers from a mocked `/dashboard/summary`
- status badge shows text + colour for every status
- real/fake form sends the right body; server error text is shown
- table turns into cards on a phone width (render at 390 px)

### Phase 7 - Driver page + phone sensors (frontend)
Build: vehicle pick, Start / Stop trip, sensor recorder, 2-minute upload, retry queue,
nearby map, 300 m warning, wake lock, "sensors blocked" message.
Tests (pure functions, fake timers):
- rotationRate deg/s -> rad/s; gravity = includingGravity - acceleration
- after 120 s one batch is sent with `seq` 1, then 2, ...
- failed upload is kept and retried with the SAME seq
- warning shows when a confirmed pothole is within 300 m, not at 400 m
- no DeviceMotion support -> clear message, Start disabled

### Phase 8 - Simulator + seed + end-to-end (both)
Build: `scripts/seed.py` (admin, inspector, drivers, OSM bumps, simulated weeks of history),
simulator sending fixture rides as trips through the real batch endpoint.
Tests:
- end-to-end (pytest, real app + DB): 3 simulated drivers drive over the same pothole ->
  admin notification -> assign -> inspector real -> repair scheduled -> fixed
- seed runs twice without duplicates

### Phase 9 - Docker build + AWS deploy (both)
Build: `docker compose -f docker-compose.prod.yml build` works; deploy per `docs/DEPLOY.md`.
Tests / checks:
- prod images build; `curl /healthz` and `/api/health` return 200 locally behind Caddy
- after deploy: login on a real phone over HTTPS, one real trip uploads a batch
- the end-to-end test passes against the deployed URL (`API_URL=https://... pytest tests/e2e`)

## Who builds what (two laptops at the same time)

| A: Mac, Claude Code (Opus 5.5 medium) | B: Windows, Codex |
|---|---|
| backend part of Phase 0, then Phases 1, 2, 3, 4 | frontend part of Phase 0, then Phases 5, 6, 7 (mock data first) |
| updates `docs/API_ROUTES.md` as each route is done | switches a page from mock to real API when its route is `done` |

Backend route order (what the frontend needs first): auth #2-4 -> dashboard + potholes #11-20 ->
notifications + admin #21-27 -> trips + batches #5-10.
Each person edits only their own folder. Join after backend Phase 4 + frontend Phase 6,
then Phase 8 (end-to-end) and Phase 9 (AWS) together.
