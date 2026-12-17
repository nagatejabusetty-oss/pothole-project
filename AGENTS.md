# AGENTS.md — Pothole Early Warning (for Codex on Windows)

Read `CLAUDE.md` first: project goal, folder layout, datasets, git workflow, honesty rules.
Also follow these rule files:
- `.claude/rules/backend.md` (FastAPI + PostGIS)
- `.claude/rules/frontend.md` (React + Leaflet + Recharts)

Ignore the Claude-only parts of CLAUDE.md (Advisor, subagents, skills, `/clear`, models).

## What we are building (full app)

Driver phone (web app) records motion + GPS -> uploads a batch every 2 min -> backend runs the
model -> groups reports into potholes -> after N different vehicles, a pothole goes to an
inspector -> inspector marks real / fake -> admin schedules repair -> fixed.
Login with roles: driver, inspector, admin. Dashboard counts potholes within 10 km.
Frontend: React + Tailwind, dark theme, responsive (driver = phones, admin = laptop).

## How to work (MOST IMPORTANT)
- Follow `docs/BUILD_PLAN.md`: ONE phase at a time, tests first, a phase is done only when all its
  tests pass. Start each session by reading `docs/PROGRESS.md`; update it at the end of each phase.
- Run tests after every change: `cd backend; pytest -x -q` and `cd frontend; npm test -- --run`.
- Every time you add or change a route, update `docs/API_ROUTES.md` in the same commit
  (table row + details block). The frontend is built from that file.
- Never delete, skip or weaken a failing test. Fix the code. If the test seems wrong, ask.
- Bike / highway data is out of scope for the web app.

Read these before writing code:
- `docs/BUILD_PLAN.md` - phases + test rules (what to build in which order)
- `docs/API_ROUTES.md` - every route: role, body, response, errors, which page uses it
- `docs/DB_SCHEMA.md` - tables, ER diagram, status flow, settings (source of truth)
- `.claude/rules/backend.md` - endpoints, auth, batch processing steps
- `.claude/rules/frontend.md` - pages for each role, phone sensor rules
- `docs/BACKEND_HANDOFF.md` - how to call the model
- `docs/DEPLOY.md` - AWS: load balancer (HTTPS) -> EC2 server(s) with `docker-compose.prod.yml` -> RDS.
  `backend/Dockerfile`, `frontend/Dockerfile`, `deploy/Caddyfile` are already written: keep them working

## Your part

- You own `frontend/` ONLY. Do NOT edit `backend/` or `ai/`: A builds the backend on the Mac
  (Claude Code). Need a new or changed route? Ask A; do not add it yourself.
- Build pages from `docs/API_ROUTES.md`. Until a route's status is `done`, use mock data that
  matches its example in that file (`frontend/src/mocks/`). Switch to the real API when it is `done`.
- The model comes from A as `ai/models/*.joblib`. Never retrain here.
- The batch pipeline (and admin-only `/predict`) calls the real model through `predict_window()` in `ai/predict.py` and returns
  `{label, confidence, severity, lat, lon}`. Read `docs/BACKEND_HANDOFF.md` first.
- Import feature code from `ai/features.py`. Never copy it.

## Windows notes

- OS is Windows. Use PowerShell-safe commands. Activate venv with `.venv\Scripts\activate`.
- Use npm / Python commands, not bash or `.ps1` scripts, so the Mac side runs the same.
- Keep LF line endings (`.gitattributes` handles it).

## Commands

```
docker compose up -d db                       # PostGIS database
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt   # only to RUN A's backend
python -m db.migrate; python -m scripts.seed   # tables + demo users / data
uvicorn main:app --reload --port 4000
pytest
cd frontend; npm install; npm run dev     # port 5173
```

## Style

- Short replies, simple English.
- Branch per task (`backend/<task>`, `frontend/<task>`). Never commit to `main`.
- Small commits. Never commit `.env`, `node_modules/`, `.venv/`, `data/`.
