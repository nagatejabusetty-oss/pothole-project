# AGENTS.md — Pothole Early Warning (for Codex on Windows)

Read `CLAUDE.md` first: project goal, folder layout, datasets, git workflow, honesty rules.
Also follow these rule files:
- `.claude/rules/backend.md` (FastAPI + PostGIS)
- `.claude/rules/frontend.md` (React + Leaflet + Recharts)

Ignore the Claude-only parts of CLAUDE.md (Advisor, subagents, skills, `/clear`, models).

## Your part

- You own `backend/` and `frontend/`. Do NOT edit `ai/` — ask A (model owner) instead.
- The model comes from A as `ai/models/*.joblib`. Never retrain here.
- `/predict` calls the real model through `predict_window()` in `ai/predict.py` and returns
  `{label, confidence, severity, lat, lon}`. Read `docs/BACKEND_HANDOFF.md` first.
- Import feature code from `ai/features.py`. Never copy it.

## Windows notes

- OS is Windows. Use PowerShell-safe commands. Activate venv with `.venv\Scripts\activate`.
- Use npm / Python commands, not bash or `.ps1` scripts, so the Mac side runs the same.
- Keep LF line endings (`.gitattributes` handles it).

## Commands

```
cd backend; python -m venv .venv; .venv\Scripts\activate; pip install -r requirements.txt
uvicorn main:app --reload --port 4000
cd frontend; npm install; npm run dev     # port 5173
```

## Style

- Short replies, simple English.
- Branch per task (`backend/<task>`, `frontend/<task>`). Never commit to `main`.
- Small commits. Never commit `.env`, `node_modules/`, `.venv/`, `data/`.
