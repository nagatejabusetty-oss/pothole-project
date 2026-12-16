# DECISIONS NEEDED (written 16 Dec 2026 by the AI part)

CLAUDE.md and AGENTS.md were NOT changed. Each item says what I found, which file the number
comes from, and what I suggest. You decide. Until then the build follows CLAUDE.md as it is.

## A. Decisions that touch the main theme

### 1. "Highways": our data has no highway potholes
- Pothole speeds in RoadSens (km/h, 10th / 50th / 90th percentile): 6.9 / 13.6 / 30.4.
  Normal RoadSens driving: 10.9 / 30.2 / 54.6. (`reports/research_checks.json`)
- PVS goes fast (normal rides, 90th percentile 81 km/h) but has NO potholes.
- So we cannot show "detects a small pothole at highway speed" with this data.
  CLAUDE.md already says "trained on city / low-speed data". Good.
- Options: (a) keep: "built for highways, tested on city data" (my pick, honest);
  (b) tell the story as city roads first, highway next; (c) collect a few highway rides.

### 2. The pothole labels are loose. This is probably the main reason recall is low
- The kept label window (first 2 s after the button press) holds the biggest jolt in only
  34.2% of pothole events. Pure chance would be 25%. (`reports/label_timing.json`)
  So about 2 of every 3 "pothole" training windows may not contain the jolt.
- Even the whole annotated span holds the biggest jolt only 52.3% of the time (chance 42.3%).
- There is NO fixed time shift: 33.6% of peaks are before the press, chance is 37.5%.
- 149 pothole runs became only 109 pothole windows: 40 runs are shorter than 2 s, so they
  make no window at all (149 - 40 = 109). 27% of the events never reach training.
- Options: (a) keep the rule "press + 2 s" (current); (b) centre the window on the biggest
  jolt inside [press - 1 s, end of span] (NOT TESTED; if tested it must be scored per event,
  not on jolt-centred windows, or recall will look better than it really is);
  (c) keep (a) and state "weak labels" as a limit of the evidence in the README.

### 3. Keep or drop the speed features? (`speed`, `speed_drop`, `jolt_over_speed`)
- 5-fold pothole recall: WITH speed 0.26 +- 0.13, WITHOUT 0.21 +- 0.09. The gap is smaller
  than the noise. (`reports/research_checks.json`)
- Risk: potholes in our data are SLOW (median 13.6 km/h vs 30.2 normal). The model can learn
  "slow = pothole". On a highway that is the wrong way round.
- My pick: ship `models/rf_nospeed.joblib`; use speed only to scale severity.
  Now the default is `models/rf.joblib` (with speed), as CLAUDE.md says.

### 4. PVS "false pothole rate 0%" is NOT proof
- A simple model tells RoadSens windows from PVS windows 96.6% of the time (97.97% with speed).
  Always guessing "PVS" gives 85.5%. (`reports/research_checks.json`, check 3c)
- So a model can learn "looks like PVS = not a pothole". A 0% there says nothing about potholes.
- Suggest: README and slides quote RoadSens test numbers as the main score; PVS only as a
  "bump / normal sanity check".

### 5. One split is too noisy to quote
- Only 109 pothole windows in total (13 to 31 per fold). Single 80/20 split: recall 0.30.
  5-fold: recall 0.26 +- 0.13, precision 0.44 +- 0.19, average precision 0.29 +- 0.14.
- Suggest: add "5-fold GroupKFold by session, report mean +- std" to the training plan.

### 6. Random Forest or 1D-CNN? (single split, 20 pothole test windows, `reports/summary.md`)

| Model | Pothole recall | Non-potholes wrongly flagged (RoadSens) | Recall / false rate |
|---|---|---|---|
| Random Forest (with speed) | 0.30 | 7.3% | 4.1 |
| Random Forest (no speed) | 0.10 | 4.2% | 2.4 |
| 1D-CNN | 0.70 | 45.7% | 1.5 |

- A random guesser that flags 46% of windows would also reach recall near 0.46. The CNN is
  close to that (ratio 1.5; a guesser gives 1.0). It flags 0% of PVS windows, so it probably
  learned "looks like RoadSens = pothole" (see item 4). I do NOT suggest shipping the CNN.
- The CNN was not run through the 5-fold check. These are single-split numbers.
- Many vehicles at one spot do not fix this: a rough patch can trigger a false alarm for every
  vehicle, and clustering would add those alarms together instead of removing them.

### 7. Backend handoff: `/predict` and `speed_drop`
- `.claude/rules/ai.md` says `/predict` gets ONE speed value. Then `speed_drop` is always 0,
  but the default `rf.joblib` uses it (importance 0.085). The model would see a feature it
  never saw in training.
- Decide: (a) the backend sends 200 speed values per window (one per sample), or
  (b) we retrain without `speed_drop` (or without all speed features, item 3).
- File to load now: `ai/models/rf.joblib` (a dict: `model`, `features`, `classes`, `variant`,
  `versions`). Version pins must match `ai/requirements.txt`.
- Backend must IMPORT `features_from_window(samples)` from `ai/features.py`. Do not copy the
  feature code. `ai/test_features.py` checks it equals the training features.

## B. Smaller points (no theme change)

8. Severity = peak jolt grows with speed. "Jolt grows over weeks" across different vehicles
   must be compared in the same speed band, or scaled by speed. Otherwise the growth is fake.
9. I added two features beyond the CLAUDE.md list: `vert_rms` and `hacc_peak`. CNN channels are
   `vert`, `hacc`, `gyro_mag` (not raw ax..gz), so phone mounting cannot matter
   (RoadSens vertical = y axis, PVS vertical = z axis).
10. The 5 RoadSens "normal" sessions have no GPS, so no speed. Speed models skip them
    (433 windows). Speed is never invented.
11. Clean-up owed: `ai/requirements.txt` still lists fastapi / uvicorn / pydantic (they belong
    to the backend); the `train-evaluate` and `dataset-adapter` skills still mention bike data;
    `AGENTS.md` must be kept in sync with CLAUDE.md.
