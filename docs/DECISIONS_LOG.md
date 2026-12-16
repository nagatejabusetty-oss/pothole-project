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
