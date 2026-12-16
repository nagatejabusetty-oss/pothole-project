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
- Never switch models in the middle of a chat (each model has its own cache).
- Advisor (Opus): call it at the START of a multi-step or risky task, and ONCE before
  saying "done". Not on every step. After using it, tell me what it changed or confirmed.
- Use the `bulk-reader` subagent (Haiku) ONLY for bulky read/summarise jobs: searching many
  files, summarising long logs, scanning big CSV folders. Never for edits or decisions.
- Never print or `cat` a whole CSV. Use `head -5`, `wc -l`, or pandas `.info()` / `.describe()`.
- Long workflows live in skills (`.claude/skills/`). Use them instead of re-planning:
  - `dataset-adapter` → convert RoadSens / PVS / bike CSVs to the common format
  - `train-evaluate` → windows, features, Random Forest, 1D-CNN, metrics, report
  - `bike-data-merge` → merge Sensor Logger files + pillion labels by epoch time
- Folder-specific rules auto-load from `.claude/rules/` (ai, backend, frontend).

## Folder layout

```
ai/
  adapters/        roadsens.py, pvs.py, bike.py  -> common format
  preprocess.py    speed from GPS, gravity angle fix, label cleanup
  features.py      2-sec windows -> feature table
  train_rf.py      Random Forest
  train_cnn.py     1D-CNN (PyTorch)
  evaluate.py      per-dataset metrics + confusion matrix
  api.py           FastAPI POST /predict
  models/          saved models (small files only)
  reports/         metrics JSON + PNG plots (commit these, they are evidence)
simulator/         replays a CSV -> /predict -> backend (acts like many phones)
backend/           Node + Express + PostgreSQL/PostGIS
frontend/          React + Leaflet + Recharts
data/raw/          roadsens/, pvs/, bike/   (NOT in git)
data/processed/    common-format parquet     (NOT in git)
docs/              idea doc, slides, video script
```

## Datasets (what each one teaches the model)

| Dataset | Role | Key facts |
|---|---|---|
| RoadSens-4M (Figshare, CC BY 4.0) | MAIN. Only source of pothole labels | 100 Hz. accel x/y/z (gravity removed), gravity x/y/z, gyro x/y/z, lat/lon, `seconds_elapsed`, `annotation_text` ("Pothole"/"Bump"). No speed column. City 10-20 km/h. One car. Little normal data. Labels ~4 s long → use start + ~2 s. Skip `99.csv` (broken). Zip at `~/Downloads/30341143.zip`, inner files are `.rar` |
| PVS (Kaggle) | Teaches "NOT a pothole": bumps + normal road | NO pothole label. Use only bump + normal. Has speed. NO gravity column (estimate with slow moving average) and accel INCLUDES gravity. Several sensor positions: use dashboard. Check units (g vs m/s², deg/s vs rad/s) |
| Our bike data (Sensor Logger) | Real target: highway speed, bike, Indian roads | Same app as RoadSens. Separate files (Accelerometer, Gravity, Gyroscope, Location with speed) + pillion Annotation file → merge by epoch time. Comes LATER |
| OpenStreetMap | Filter only, never training | Remove toll gates / speed breakers from alerts |

Classes: `pothole`, `bump`, `normal`.

## Training plan (ONE model, mixed data)

1. **Now:** train on RoadSens + PVS only.
2. **Later:** add bike data, retrain, show "before vs after bike data" scores in README.

Split by session/ride, NEVER by row (neighbour windows leak answers):

| Dataset | Train | Test |
|---|---|---|
| RoadSens | 80% of sessions | 20% of sessions |
| PVS | sessions 1-6 (bump + normal) | sessions 7-9 |
| Bike | 70% of rides | 30% of rides |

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
simulator (replay CSV) -> FastAPI /predict -> Node+Express -> PostgreSQL+PostGIS
  (cluster reports with ST_DWithin ~15 m) -> React + Leaflet map + Recharts
  -> notifications list, "Mark fixed" button
```

- Severity = peak vertical jolt. Growth over weeks is SIMULATED: say so in README.
- PoC uses the Sensor Logger app. Production = light SDK inside delivery / cab apps.
- Skip: auth, own mobile app, email/SMS.

## Plan

- Day 1: each part works alone (model + /predict, backend + DB, map UI, data collection).
- Day 2: connect parts, clustering, notifications.
- Day 3 (19 Dec): README, idea doc, ≤10 slides, 2-min video, submit.

Roles: A = AI model + FastAPI | B = Node/Express + PostGIS | C = React + Leaflet |
D = bike data + idea doc (A helps on rides).

## Commands

```
# AI (Python 3.11)
cd ai && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python -m adapters.roadsens && python -m adapters.pvs
python train_rf.py && python evaluate.py
uvicorn api:app --reload --port 8000

# Backend
cd backend && npm install && npm run dev        # port 4000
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
