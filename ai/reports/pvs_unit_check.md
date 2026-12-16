# PVS unit check (measured, PVS 1 dashboard sensor)
- speed: my haversine GPS speed (km/h) / raw `speed` column = 3.61 -> raw is m/s, converted x3.6.
- gyro: std 4.4-5.5 -> deg/s; after x pi/180 = 0.08-0.10 rad/s (RoadSens gyro std 0.075-0.156 rad/s).
- accel: az mean 9.72 -> already m/s^2, includes gravity.
- gravity window: centred rolling mean. 2 s and 5 s gave the same bump peak |vert| (p95 4.05 vs 4.13) -> 2 s chosen.
- labels one-hot except 3 of ~1.1M rows (bump edge, two columns on): bump wins. bad_road columns never used.
