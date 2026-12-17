# Pothole Early Warning (IIT Madras CoERS Road Safety Hackathon 2027)

Detect SMALL potholes early on HIGHWAYS from phone motion sensors (no camera, no extra
hardware). Many vehicles report jolts → cluster repeated spots → track if the jolt grows →
show on a map → notify the road authority. City roads = bonus.

Theme 1: safer speeds on highways. Team of 4. Submit by 19 Dec 2026 (deadline 20 Dec).
Scored: impact 25, PoC repo 20, novelty 10, technical 10, evidence 10, feasibility 10,
video 10, scalability/cost 5. The repo is worth 20 points: keep it clean and runnable.

## How to work (save tokens)

- Replies: short, plain English, simple words. No long explanations unless asked.
- One task per chat. Run `/clear` between tasks.
- Show each change (diff or short summary) before saving files that change behaviour.
- Model: **Opus 5.5, effort medium** writes ALL code (backend + ai). Set in `.claude/settings.json`.
- **Opus 5.5 effort high** ONLY for a real hard decision: DB schema change, concurrency / locking,
  auth and security, deploy architecture, a bug that medium could not fix after 2 tries.
  Use it for the decision, write the decision in `docs/DECISIONS_LOG.md`, then go back to medium.
  Do not use high for normal coding.
- Never switch models in the middle of a chat (each model has its own cache).
- Use the `bulk-reader` subagent (Haiku) ONLY for bulky read/summarise jobs: searching many
  files, summarising long logs, scanning big CSV folders. Never for edits or decisions.
- Never print or `cat` a whole CSV. Use `head -5`, `wc -l`, or pandas `.info()` / `.describe()`.
- Long workflows live in skills (`.claude/skills/`). Use them instead of re-planning:
  - `dataset-adapter` → convert RoadSens / PVS CSVs to the common format
  - `train-evaluate` → windows, features, Random Forest, 1D-CNN, metrics, report
- Folder-specific rules auto-load from `.claude/rules/` (ai, backend, frontend).

## Folder layout

```
ai/
  adapters/        roadsens.py, pvs.py  -> common format
  preprocess.py    speed from GPS, gravity angle fix, label cleanup
  features.py      2-sec windows -> feature table (backend IMPORTS this, never copies it)
  train_rf.py      Random Forest
  train_cnn.py     1D-CNN (PyTorch)
  evaluate.py      per-dataset metrics + confusion matrix
  models/          saved models (small files only, committed)
  reports/         metrics JSON + PNG plots (commit these, they are evidence)
simulator/         replays a CSV as trips -> POST /trips/{id}/batches (acts like many phones)
backend/           ONE FastAPI app: auth, trips + batch upload (runs ai/ model), potholes,
                   inspections, dashboard,
                   notifications + PostgreSQL/PostGIS
frontend/          React + Leaflet + Recharts
data/raw/          roadsens/, pvs/   (NOT in git)
data/processed/    common-format parquet     (NOT in git)
docs/              idea doc, slides, video script
```

## Datasets (what each one teaches the model)

| Dataset | Role | Key facts |
|---|---|---|
| RoadSens-4M (Figshare, CC BY 4.0) | MAIN. Only source of pothole labels | 100 Hz. accel x/y/z (gravity removed), gravity x/y/z, gyro x/y/z, lat/lon, `seconds_elapsed`, `annotation_text` ("Pothole"/"Bump"). No speed column. City 10-20 km/h. One car. Little normal data. Labels ~4 s long → use start + ~2 s. Skip `99.csv` (broken). Zip at `~/Downloads/30341143.zip`, inner files are `.rar` |
| PVS (Kaggle) | Teaches "NOT a pothole": bumps + normal road | NO pothole label. Use only bump + normal. Has speed. NO gravity column (estimate with slow moving average) and accel INCLUDES gravity. Several sensor positions: use dashboard. Check units (g vs m/s², deg/s vs rad/s) |
| OpenStreetMap | Filter only, never training | Remove toll gates / speed breakers from alerts |

Classes: `pothole`, `bump`, `normal`.

## Training plan (ONE model, TWO datasets)

Train on RoadSens + PVS only. Own highway/bike data = future work (say so in README:
"trained on city / low-speed data; highway data is the next step").

Split by session, NEVER by row (neighbour windows leak answers):

| Dataset | Train | Test |
|---|---|---|
| RoadSens | 80% of sessions | 20% of sessions |
| PVS | sessions 1-6 (bump + normal) | sessions 7-9 |

Flow: adapter per dataset → common format
`time, ax, ay, az, gx, gy, gz, grav_x, grav_y, grav_z, lat, lon, speed, label, session_id, source`
→ same cleaning → 2-sec windows → features → merge train parts → Random Forest
(`class_weight="balanced"`) → test EACH dataset separately → same for 1D-CNN → compare.

Features per window: peak / std / range of vertical jolt, jerk, gyro peak, speed,
speed drop, jolt ÷ speed.
Main score: pothole RECALL first, then precision, then confusion matrix.
Lat/lon and time are NOT model inputs (map + windowing only). Label is the target.

## Product flow

```
driver web app / simulator (batch every 2 min) -> FastAPI (model -> reports) -> PostgreSQL+PostGIS
  (cluster reports with ST_DWithin ~15 m) -> React + Leaflet map + Recharts
  -> admin: threshold reached -> inspector: real / fake -> repair scheduled -> fixed
```

- The batch pipeline (and admin-only `/predict`) calls the real model through `predict_window()` in `ai/predict.py` and returns
  `{label, confidence, severity, lat, lon}`. See `docs/BACKEND_HANDOFF.md`.

- Severity = peak vertical jolt. Growth over weeks is SIMULATED: say so in README.
- PoC uses the Sensor Logger app. Production = light SDK inside delivery / cab apps.
- Full app (decided 16 Dec): email + password login (JWT), roles driver / inspector / admin,
  driver web app in the phone browser (uploads every 2 min), inspection real / fake, repair status,
  dashboard within 10 km. Details: `docs/DB_SCHEMA.md`, `.claude/rules/backend.md`, `frontend.md`.
- Deploy: AWS Mumbai: load balancer (HTTPS, own domain) -> EC2 server(s) running
  `docker-compose.prod.yml` -> RDS PostgreSQL + PostGIS. Local dev: Docker DB only.
- UI: React + Tailwind, dark theme, responsive (driver on phones, admin on laptop).
  See `docs/DEPLOY.md`.
- Skip: native mobile app, email/SMS (in-app notifications only).

## Plan

Web app: build in phases with tests first: `docs/BUILD_PLAN.md`, progress in `docs/PROGRESS.md`.
All API routes are documented in `docs/API_ROUTES.md` (update it with every route change).


- Day 1: each part works alone (model + /predict, backend + DB, map UI, data collection).
- Day 2: connect parts, clustering, notifications.
- Day 3 (19 Dec): README, idea doc, ≤10 slides, 2-min video, submit.

Roles: A = AI model + FULL backend (Mac, Claude Code, Opus 5.5 medium) |
B = frontend only (Windows, Codex) | D = idea doc, slides, video.
Contract between backend and frontend: `docs/API_ROUTES.md`.

## Team setup (2 laptops, 2 AI tools)

- Mac + Claude Code (backend, ai) reads CLAUDE.md + `.claude/rules/`. Windows + Codex (frontend)
  reads AGENTS.md.
  Keep AGENTS.md in sync with this file.
- Model handoff: A pushes `ai/models/*.joblib` (< 50 MB). Backend loads it. Never retrain
  on the Windows side.
- Same library versions: `backend/requirements.txt` pins scikit-learn, numpy, pandas,
  joblib to the SAME versions as `ai/requirements.txt` (no torch unless CNN ships).
- Use npm / Python commands, not bash or PowerShell scripts, so both OSes run the same.
- Line endings: `.gitattributes` with `* text=auto eol=lf`.

## Commands

```
# AI (Python 3.11)
cd ai && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
#   (Windows: .venv\Scripts\activate)
python -m adapters.roadsens && python -m adapters.pvs
python train_rf.py && python evaluate.py

# Backend (FastAPI, Python 3.11)
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
#   (Windows: .venv\Scripts\activate)
uvicorn main:app --reload --port 4000
# Frontend
cd frontend && npm install && npm run dev       # port 5173
```

## Git workflow (GitHub)

- `main` must always run. Never commit straight to `main`.
- Branch per task: `ai/<task>`, `backend/<task>`, `frontend/<task>`, `docs/<task>`.
- Small commits, clear messages: `feat(ai): add PVS adapter`, `fix(backend): ...`.
- Before push: `git pull --rebase origin main`, then run the part's quick test.
- Commit after each working step. Push and open a PR only when I say so.
- NEVER commit: `data/raw/`, `data/processed/`, `.env`, `node_modules/`, `.venv/`,
  files > 50 MB. DO commit: `ai/reports/` (metrics + plots = evidence).
- Credit RoadSens-4M (CC BY 4.0) and PVS in README.

## Honesty rules

- Never invent metrics. Every number in README must come from a file in `ai/reports/`.
- Mark simulated parts clearly (growth over weeks, many vehicles via simulator).
- Say clearly that training data is city / low-speed (RoadSens + PVS), not highway.
