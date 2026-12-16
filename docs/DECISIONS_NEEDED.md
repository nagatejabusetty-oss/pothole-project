# DECISIONS NEEDED (written 16 Dec 2026 by the AI part)

CLAUDE.md was NOT changed. Each item below says what I found, with the file the number comes
from, and what I suggest. You decide. Until you answer, the build follows CLAUDE.md as it is.

## A. Decisions that touch the main theme

### 1. "Highways" — our data has no highway potholes
- Pothole speeds in RoadSens (km/h, 10th / 50th / 90th percentile): 6.9 / 13.6 / 30.4.
  Normal RoadSens driving: 10.9 / 30.2 / 54.6. (`reports/research_checks.json`)
- PVS goes fast (normal rides 90th percentile 81 km/h) but has NO potholes.
- So we can never show "detects a small pothole at highway speed" with this data.
  CLAUDE.md already says "trained on city / low-speed data". Good.
- Options: (a) keep as is: "built for highways, tested on city data" (my pick, honest);
  (b) tell the story as city roads first, highway next; (c) collect a few highway rides
  (needs a bike or car, no time pressure from the code side).

### 2. Keep or drop the speed features? (`speed`, `speed_drop`, `jolt_over_speed`)
- 5-fold test, pothole recall: WITH speed 0.26 +- 0.13, WITHOUT 0.21 +- 0.09.
  The gap is smaller than the noise. (`reports/research_checks.json`)
- Why it is risky: potholes in our data are SLOW (median 13.6 km/h vs 30.2 normal). The
  model can learn "slow = pothole". On a highway this is the opposite of what we want.
- My pick: ship the no-speed model (`models/rf_nospeed.joblib`) and use speed only to
  scale severity. Right now the default file is `models/rf.joblib` (with speed), as CLAUDE.md says.

### 3. PVS "false pothole rate 0%" is NOT proof
- A simple model tells RoadSens windows from PVS windows 96.6% of the time (97.97% with speed).
  Guessing "always PVS" would give 85.5%. (`reports/research_checks.json`, 3c)
- So the model can learn "PVS-looking = not pothole". A 0% there says nothing about potholes.
- Real evidence = RoadSens test sessions only. Suggest: slides and README quote RoadSens
  numbers as the main score, and mention PVS only as "bump / normal sanity check".

### 4. One test split is too noisy to quote
- Only 109 pothole windows in total (13 to 31 per fold). Single 80/20 split: recall 0.30,
  5-fold: 0.26 +- 0.13 (precision 0.44 +- 0.19, average precision 0.29 +- 0.14).
- Suggest: add "5-fold GroupKFold by session, report mean +- std" to the training plan.

### 5. Model choice: Random Forest or 1D-CNN? (single split, 20 pothole windows)

| Model | Pothole recall | Pothole precision | Non-potholes wrongly flagged |
|---|---|---|---|
| Random Forest (with speed) | 0.30 | 0.23 | 7.3% |
| Random Forest (no speed) | 0.10 | 0.13 | 4.2% |
| 1D-CNN | 0.70 | 0.10 | 45.7% |

- (`reports/summary.md`). The CNN finds more potholes but raises many false alarms.
- Because we cluster many vehicles at one spot (15 m), false alarms from one vehicle matter
  less. This is a theme question: do we want "catch early, more noise" or "few, sure alerts"?

## B. Smaller points for CLAUDE.md (no theme change)

6. Severity = peak jolt grows with speed. "Jolt grows over weeks" across different vehicles
   must be compared at the same speed band, or scaled by speed. Otherwise it is fake growth.
7. Labels are noisy, but there is NO fixed time shift. Only 33.6% of jolt peaks come before the
   button press (random would be 37.5%), and 34.2% fall in the first 2 s we keep (random 25%).
   (`reports/label_timing.json`). Suggest: keep "start + 2 s". No change needed.
8. Window features: I added `vert_rms` and `hacc_peak` to the list in CLAUDE.md.
   CNN channels are `vert`, `hacc`, `gyro_mag` (not raw ax..gz), so the phone mounting
   (RoadSens vertical = y, PVS vertical = z) cannot matter.
9. The 5 RoadSens "normal" sessions have no GPS, so no speed. The speed models skip them
   (433 windows). Speed is never invented.
10. Clean-up owed: `ai/requirements.txt` still lists fastapi / uvicorn / pydantic (they now belong
    to the backend); `.claude/skills/train-evaluate` and `dataset-adapter` still mention bike
    data; `AGENTS.md` must be kept in sync with CLAUDE.md.
