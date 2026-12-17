-- Default settings (docs/DB_SCHEMA.md). Safe to run again: never overwrites an admin's change.
INSERT INTO settings (key, value) VALUES
    ('vehicle_threshold', '3'),
    ('cluster_radius_m', '15'),
    ('filter_radius_m', '25'),
    ('merge_gap_s', '2'),
    ('nearby_radius_km', '10'),
    ('warn_radius_m', '300'),
    ('min_confidence', '0')
ON CONFLICT (key) DO NOTHING;
