# Database schema + ER diagram (PostgreSQL 16 + PostGIS)

Source of truth for the backend database. Local: PostGIS in Docker. Production: AWS RDS. Codex builds `backend/db/migrations/001_init.sql` from this.
Rules for HOW the backend uses these tables: `.claude/rules/backend.md`.

## ER diagram

```mermaid
erDiagram
    users ||--o{ vehicles : owns
    vehicles ||--o{ trips : makes
    trips ||--o{ sensor_batches : uploads
    sensor_batches ||--o{ reports : produces
    vehicles ||--o{ reports : "detected by"
    potholes ||--o{ reports : groups
    potholes ||--o{ inspections : has
    users ||--o{ inspections : "inspector does"
    potholes ||--o{ pothole_events : "status history"
    users ||--o{ pothole_events : "actor (null = system)"
    users ||--o{ notifications : receives
    potholes ||--o{ notifications : about
    users ||--o{ potholes : "assigned inspector"

    users {
        bigint id PK
        text email UK
        text password_hash
        text name
        text role "driver | inspector | admin"
        bool is_active
        timestamptz created_at
    }
    vehicles {
        bigint id PK
        bigint owner_id FK
        text type "car | bike | auto | bus | truck"
        text label "nullable, e.g. plate"
        bool simulated
        timestamptz created_at
    }
    trips {
        bigint id PK
        bigint vehicle_id FK
        text status "active | ended"
        timestamptz started_at
        timestamptz ended_at
        bool simulated
    }
    sensor_batches {
        bigint id PK
        bigint trip_id FK
        int seq "UK with trip_id"
        timestamptz started_at
        timestamptz ended_at
        real raw_rate_hz
        int sample_count
        int window_count
        int pothole_windows
        text status "received | processed | failed"
        text error
        timestamptz created_at
    }
    reports {
        bigint id PK
        bigint batch_id FK
        bigint vehicle_id FK
        bigint pothole_id FK "null if filtered"
        geography geom "Point 4326"
        timestamptz detected_at
        real severity "raw peak jolt m/s2"
        text severity_level "low | medium | high"
        real confidence
        real speed_kmh "nullable"
        text speed_band "slow | mid | fast"
        text filtered_reason "null | near_speed_bump | near_toll"
        bool simulated
    }
    potholes {
        bigint id PK
        geography geom "centroid Point 4326"
        text status
        int report_count
        int vehicle_count "distinct vehicles"
        real avg_severity
        real max_severity
        text severity_level
        bigint assigned_inspector_id FK
        date repair_due_date
        timestamptz first_seen
        timestamptz last_seen
        timestamptz status_changed_at
    }
    inspections {
        bigint id PK
        bigint pothole_id FK
        bigint inspector_id FK
        text verdict "real | fake"
        text observed_level "low | medium | high, nullable"
        text notes
        timestamptz inspected_at
    }
    pothole_events {
        bigint id PK
        bigint pothole_id FK
        text from_status
        text to_status
        bigint actor_id FK "null = system"
        text note
        timestamptz created_at
    }
    notifications {
        bigint id PK
        bigint user_id FK "recipient"
        bigint pothole_id FK
        text type
        text message
        timestamptz read_at
        timestamptz created_at
    }
    osm_features {
        bigint id PK
        bigint osm_id
        text type "speed_bump | toll_gate"
        geography geom "Point 4326"
    }
    settings {
        text key PK
        text value
        timestamptz updated_at
    }
```

## Pothole status flow

```
detected ──(vehicle_count >= threshold)──> pending_inspection
pending_inspection ──(inspector: real)──> confirmed ──(admin)──> repair_scheduled ──(inspector/admin)──> fixed
pending_inspection ──(inspector: fake)──> rejected
fixed / rejected ──(threshold reached AGAIN by reports after status_changed_at)──> reopened ──> (same as pending_inspection)
```

- `detected`: below threshold. Hidden from drivers. Admin sees it greyed out.
- Drivers see only `confirmed` and `repair_scheduled`.
- Every status change writes one `pothole_events` row (who, from, to, note). No status change without it.
- Allowed statuses (CHECK): `detected, pending_inspection, confirmed, rejected, repair_scheduled, fixed, reopened`.

## Notification types
`threshold_reached` (to all admins), `inspection_assigned` (to inspector), `confirmed`, `rejected`,
`repair_scheduled`, `fixed`, `reopened`, `severity_grew` (to admins).

## Settings (seeded defaults, admin can edit)

| key | default | meaning |
|---|---|---|
| vehicle_threshold | 3 | distinct vehicles before a pothole goes to inspection |
| cluster_radius_m | 15 | report joins a pothole within this distance |
| filter_radius_m | 25 | drop detections this close to an OSM speed bump / toll gate |
| merge_gap_s | 2 | pothole windows of ONE vehicle within this gap = one report |
| nearby_radius_km | 10 | dashboard + driver map radius |
| warn_radius_m | 300 | driver warning distance |
| min_confidence | 0 | 0 = argmax rule (the tested operating point, `ai/reports/operating_point.md`) |

## Must-have constraints and indexes
- `users.email` UNIQUE. `sensor_batches (trip_id, seq)` UNIQUE (safe retries).
- CHECK constraints on every enum-like text column above.
- GIST index on `reports.geom`, `potholes.geom`, `osm_features.geom`.
- B-tree index on `potholes.status`, `reports.pothole_id`, `reports.vehicle_id`, `notifications (user_id, read_at)`.
- Foreign keys `ON DELETE CASCADE` only from children of `trips`; never cascade-delete potholes or users.
- Raw sensor samples are NOT stored in the database (too big). Only batch summaries + reports.
