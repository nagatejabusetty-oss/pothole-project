"""Request / response bodies (pydantic v2)."""
from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

Role = Literal["driver", "inspector", "admin"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.lower()


class AdminUserIn(RegisterIn):
    role: Role


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: Role
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserPatch(BaseModel):
    is_active: bool


# ---------- vehicles + trips ----------

class VehicleIn(BaseModel):
    type: Literal["car", "bike", "auto", "bus", "truck"]
    label: str | None = Field(default=None, max_length=50)
    simulated: bool = False


class VehicleOut(BaseModel):
    id: int
    type: str
    label: str | None
    simulated: bool
    created_at: datetime


class TripIn(BaseModel):
    vehicle_id: int


class TripOut(BaseModel):
    id: int
    vehicle_id: int
    status: Literal["active", "ended"]
    started_at: datetime
    ended_at: datetime | None
    simulated: bool


# ---------- sensor batch (phone sends every 2 minutes) ----------

MAX_BATCH_MS = 150_000


class Samples(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    t: list[float]  # ms since started_at
    ax: list[float]
    ay: list[float]
    az: list[float]
    gx: list[float]
    gy: list[float]
    gz: list[float]
    grav_x: list[float]
    grav_y: list[float]
    grav_z: list[float]

    @model_validator(mode="after")
    def same_length_and_time_order(self):
        n = len(self.t)
        if n < 2:
            raise ValueError("need at least 2 samples")
        bad = [k for k in type(self).model_fields if len(getattr(self, k)) != n]
        if bad:
            raise ValueError(f"all sample arrays must have the same length as t ({n}); different: {bad}")
        if not all(b > a for a, b in zip(self.t, self.t[1:])):
            raise ValueError("t must always increase")
        if self.t[-1] - self.t[0] > MAX_BATCH_MS:
            raise ValueError(f"batch longer than {MAX_BATCH_MS // 1000} s")
        return self


class GpsFix(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    t: float
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    speed_mps: float | None = Field(default=None, ge=0, le=100)


class BatchIn(BaseModel):
    seq: int = Field(ge=0, le=10_000_000)
    started_at: AwareDatetime
    ended_at: AwareDatetime
    samples: Samples
    gps: list[GpsFix] = Field(default_factory=list, max_length=10_000)

    @model_validator(mode="after")
    def ends_after_start(self):
        if self.ended_at < self.started_at:
            raise ValueError("ended_at is before started_at")
        return self


class BatchAccepted(BaseModel):
    batch_id: int
    seq: int
    status: Literal["received", "processed", "failed"]


class BatchOut(BaseModel):
    id: int
    seq: int
    started_at: datetime
    ended_at: datetime
    raw_rate_hz: float | None
    sample_count: int
    window_count: int | None
    pothole_windows: int | None
    reports: int
    status: Literal["received", "processed", "failed"]
    error: str | None
    created_at: datetime


# ---------- /predict ----------

class PredictIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    samples: dict[str, list[float]]
    lat: float | None = None
    lon: float | None = None


class PredictOut(BaseModel):
    label: Literal["pothole", "bump", "normal"]
    confidence: float
    severity: float
    lat: float | None
    lon: float | None


# ---------- potholes, inspections, dashboard, notifications, settings ----------

PotholeStatus = Literal["detected", "pending_inspection", "confirmed", "rejected", "repair_scheduled", "fixed",
                        "reopened"]
Level = Literal["low", "medium", "high"]


class PotholeOut(BaseModel):
    id: int
    lat: float
    lon: float
    status: PotholeStatus
    report_count: int
    vehicle_count: int
    avg_severity: float | None
    max_severity: float | None
    severity_level: Level | None
    assigned_inspector_id: int | None
    repair_due_date: date | None
    first_seen: datetime
    last_seen: datetime
    status_changed_at: datetime


class NearbyOut(PotholeOut):
    distance_m: float


class ReportOut(BaseModel):
    id: int
    vehicle_id: int
    lat: float
    lon: float
    detected_at: datetime
    severity: float
    severity_level: Level
    confidence: float
    speed_kmh: float | None
    speed_band: Literal["slow", "mid", "fast"] | None
    simulated: bool


class InspectionOut(BaseModel):
    id: int
    pothole_id: int
    inspector_id: int
    inspector_name: str
    verdict: Literal["real", "fake"]
    observed_level: Level | None
    notes: str | None
    inspected_at: datetime


class EventOut(BaseModel):
    id: int
    from_status: str
    to_status: str
    actor_id: int | None
    actor_name: str | None
    note: str | None
    created_at: datetime


class PotholeDetail(PotholeOut):
    reports: list[ReportOut]
    inspections: list[InspectionOut]
    events: list[EventOut]


class HistoryRow(BaseModel):
    day: date
    speed_band: Literal["slow", "mid", "fast"] | None
    reports: int
    avg_severity: float
    max_severity: float


class AssignIn(BaseModel):
    inspector_id: int


class InspectionIn(BaseModel):
    verdict: Literal["real", "fake"]
    observed_level: Level | None = None
    notes: str | None = Field(default=None, max_length=1000)


class InspectionResult(BaseModel):
    inspection: InspectionOut
    pothole: PotholeOut


class ScheduleRepairIn(BaseModel):
    repair_due_date: date


class FixedIn(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class DashboardOut(BaseModel):
    lat: float
    lon: float
    radius_km: float
    total: int
    by_status: dict[str, int]
    by_level: dict[str, int]
    vehicles_affected: int
    detections_today: int
    filtered_today: int
    pending_inspections: int
    avg_days_to_fix: float | None


class NotificationOut(BaseModel):
    id: int
    pothole_id: int | None
    type: str
    message: str
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    unread_count: int
    items: list[NotificationOut]


class SettingOut(BaseModel):
    key: str
    value: str
    updated_at: datetime


class SettingIn(BaseModel):
    value: str = Field(max_length=50)
