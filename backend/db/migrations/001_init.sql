-- All tables. Source of truth: docs/DB_SCHEMA.md. migrate.py runs this file in ONE transaction.

CREATE TABLE users (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         text NOT NULL UNIQUE,
    password_hash text NOT NULL,
    name          text NOT NULL,
    role          text NOT NULL CHECK (role IN ('driver', 'inspector', 'admin')),
    is_active     boolean NOT NULL DEFAULT true,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE vehicles (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id   bigint NOT NULL REFERENCES users (id),
    type       text NOT NULL CHECK (type IN ('car', 'bike', 'auto', 'bus', 'truck')),
    label      text,
    simulated  boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX vehicles_owner_idx ON vehicles (owner_id);

CREATE TABLE trips (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vehicle_id bigint NOT NULL REFERENCES vehicles (id),
    status     text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
    started_at timestamptz NOT NULL DEFAULT now(),
    ended_at   timestamptz,
    simulated  boolean NOT NULL DEFAULT false
);
CREATE INDEX trips_vehicle_idx ON trips (vehicle_id);

CREATE TABLE sensor_batches (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trip_id         bigint NOT NULL REFERENCES trips (id) ON DELETE CASCADE,
    seq             int NOT NULL,
    started_at      timestamptz NOT NULL,
    ended_at        timestamptz NOT NULL,
    raw_rate_hz     real,
    sample_count    int NOT NULL DEFAULT 0,
    window_count    int,
    pothole_windows int,
    status          text NOT NULL DEFAULT 'received' CHECK (status IN ('received', 'processed', 'failed')),
    error           text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (trip_id, seq)
);

CREATE TABLE potholes (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    geom                  geography(Point, 4326) NOT NULL,
    status                text NOT NULL DEFAULT 'detected' CHECK (status IN (
                              'detected', 'pending_inspection', 'confirmed', 'rejected',
                              'repair_scheduled', 'fixed', 'reopened')),
    report_count          int NOT NULL DEFAULT 0,
    vehicle_count         int NOT NULL DEFAULT 0,
    avg_severity          real,
    max_severity          real,
    severity_level        text CHECK (severity_level IN ('low', 'medium', 'high')),
    assigned_inspector_id bigint REFERENCES users (id),
    repair_due_date       date,
    first_seen            timestamptz NOT NULL DEFAULT now(),
    last_seen             timestamptz NOT NULL DEFAULT now(),
    status_changed_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX potholes_geom_idx ON potholes USING gist (geom);
CREATE INDEX potholes_status_idx ON potholes (status);

CREATE TABLE reports (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_id        bigint NOT NULL REFERENCES sensor_batches (id) ON DELETE CASCADE,
    vehicle_id      bigint NOT NULL REFERENCES vehicles (id),
    pothole_id      bigint REFERENCES potholes (id),
    geom            geography(Point, 4326) NOT NULL,
    detected_at     timestamptz NOT NULL,
    severity        real NOT NULL,
    severity_level  text NOT NULL CHECK (severity_level IN ('low', 'medium', 'high')),
    confidence      real NOT NULL,
    speed_kmh       real,
    speed_band      text CHECK (speed_band IN ('slow', 'mid', 'fast')),
    filtered_reason text CHECK (filtered_reason IN ('near_speed_bump', 'near_toll')),
    simulated       boolean NOT NULL DEFAULT false
);
CREATE INDEX reports_geom_idx ON reports USING gist (geom);
CREATE INDEX reports_pothole_idx ON reports (pothole_id);
CREATE INDEX reports_vehicle_idx ON reports (vehicle_id);

CREATE TABLE inspections (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pothole_id     bigint NOT NULL REFERENCES potholes (id),
    inspector_id   bigint NOT NULL REFERENCES users (id),
    verdict        text NOT NULL CHECK (verdict IN ('real', 'fake')),
    observed_level text CHECK (observed_level IN ('low', 'medium', 'high')),
    notes          text,
    inspected_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX inspections_pothole_idx ON inspections (pothole_id);

CREATE TABLE pothole_events (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pothole_id  bigint NOT NULL REFERENCES potholes (id),
    from_status text NOT NULL,
    to_status   text NOT NULL,
    actor_id    bigint REFERENCES users (id),  -- NULL = system
    note        text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX pothole_events_pothole_idx ON pothole_events (pothole_id);

CREATE TABLE notifications (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    bigint NOT NULL REFERENCES users (id),
    pothole_id bigint REFERENCES potholes (id),
    type       text NOT NULL CHECK (type IN (
                   'threshold_reached', 'inspection_assigned', 'confirmed', 'rejected',
                   'repair_scheduled', 'fixed', 'reopened', 'severity_grew')),
    message    text NOT NULL,
    read_at    timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_user_read_idx ON notifications (user_id, read_at);

CREATE TABLE osm_features (
    id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_id bigint UNIQUE,
    type   text NOT NULL CHECK (type IN ('speed_bump', 'toll_gate')),
    geom   geography(Point, 4326) NOT NULL
);
CREATE INDEX osm_features_geom_idx ON osm_features USING gist (geom);

CREATE TABLE settings (
    key        text PRIMARY KEY,
    value      text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
