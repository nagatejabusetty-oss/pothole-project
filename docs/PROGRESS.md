# Progress (update at the end of every phase)

| phase | status | tests | branch | notes |
|---|---|---|---|---|
| 0 Setup | done | backend: 5, frontend: 1 passed | backend/phase-0, frontend/phase-0 | backend: /health, migrate, test DB, model load. Frontend: Vite + React + Tailwind 4 (dark), Vitest, CI both jobs |
| 1 DB + auth + roles | done | backend: 28 passed | backend/phase-1-auth | all tables (001), settings seed (002), register/login/me, admin users, {"error"} format |
| 2 Trips + batch + model | done | backend: 63 passed | backend/phase-2-ingest | vehicles, trips, batch upload (gzip, retry-safe), ingest steps 1-6, OSM filter, /predict |
| 3 Cluster + status + notify | done | backend: 124 passed | backend/phase-3-cluster | clustering 15 m, threshold, 49 status pairs, reopen, growth, grid-cell lock (4-thread test) |
| 4 Inspector + admin + dashboard API | done | backend: 165 passed | backend/phase-4-apis | all 28 routes done; smoke-tested with real uvicorn + curl |
| 5 Frontend base | done | frontend: 16 passed | frontend/phase-5-auth | api.js (JWT, 401 -> /login), login/register, role routing, dark layouts (driver bottom nav, admin sidebar/menu, inspector both) |
| 6 Admin + inspector pages | done | frontend: 46 passed | frontend/phase-6-admin | dashboard (cards, map, table/cards, filter, sort), pothole detail (chart per speed band, timeline, assign / schedule / fixed, real-fake form), queue, users, settings, bell |
| 7 Driver page + sensors | done | frontend: 68 passed | frontend/phase-7-driver | vehicle pick/add, Start/Stop, DeviceMotion recorder (deg/s -> rad/s, gravity), batch every 2 min (gzip), retry queue same seq (survives reload), nearby map, 300 m warning + beep, wake lock, iPhone permission. Checked: real modules -> real backend (202, processed, 2 reports); headless Chrome 390/1280 px, no errors, no sideways scroll. NOT yet tested on a real phone (sensors need HTTPS -> phase 9): check grav_z sign vs Sensor Logger |
| 8 Simulator + seed + e2e | backend done | backend: 169 passed | backend/phase-8-seed-sim | seed (twice-safe), simulator (real HTTP), e2e 3 drivers -> fixed. Join with frontend still to do |
| 9 Docker + AWS | in progress | - | - | backend image builds + runs locally (no .env inside, model loads). AWS deploy not done |

Status: not started / in progress / done. Tests: e.g. "34 passed".
Known problems (open bugs, skipped items) go here so the next session sees them.

## Known problems

- Frontend is built by A (B could not finish it).
- Backend tests print a Starlette warning (`httpx` with TestClient is deprecated). Harmless for now.
- Backend: if a server dies while a batch is processing, the batch stays `received` (no automatic retry).
- Backend: `backend/.env` must have `JWT_SECRET` (32+ chars), else login answers 500.
- Demo OSM points in `backend/data/osm_demo.geojson` are made up (negative osm_id). Load a real Overpass export before the demo.
