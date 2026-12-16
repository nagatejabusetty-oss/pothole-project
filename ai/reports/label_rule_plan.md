# Label rule experiment: plan written BEFORE any result (16 Dec 2026)

Question: does labelling the jolt itself (rule "peak") beat labelling "press + 2 s" (rule "press")?

Rules
- press (current): label rows from the button press to press + 2 s. Runs shorter than 2 s give no window.
- peak: find the biggest |vertical jolt| in [press - 1 s, min(end of span, press + 5 s)];
  label peak - 1 s .. peak + 1 s. Same rule for potholes AND bumps. Pothole wins an overlap.
  Rows within 2 s of the block (and of the span) are dropped, as before.
- Search window and 1 s half-width are fixed now and will not be tuned after seeing results.

Fair test (event level, same for both rules)
- Folds: RoadSens sessions assigned to 5 folds ONCE (seed 42), same folds for both rules.
- Train = RoadSens train folds (rule windows) + PVS sessions 1-6. Test = held-out RoadSens fold.
- Test windows come from the continuous raw files (0.25 s step), so they do not depend on any rule.
- Event = every annotated Pothole run (149). Event score = best P(pothole) over windows with centre in
  [press - 1 s, min(end, press + 5 s)].
- Null zones = 5 s zones with no annotation within 3 s. Scored the same way (best window in the zone).
- Metric: pothole recall at the threshold where 10% of null zones are false alarms (per model).
  Also: AUC events vs null zones, bump events flagged at that threshold, baseline = vert_peak alone.
- Both feature sets: speed (default) and nospeed.

Decision rule
- Adopt "peak" ONLY if, for BOTH feature sets, the paired session-bootstrap 95% CI of
  (recall_peak - recall_press) is above 0 (1000 resamples, seed 42, same resamples for both rules).
- Otherwise keep "press" and record the result (notice item 2, option c).
- Event-level numbers are NOT comparable with the window-level numbers in summary.md.
