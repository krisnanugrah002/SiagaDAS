from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

DrillStatus = Literal["PLANNED", "ONGOING", "COMPLETED", "CANCELLED"]
RouteCheckStatus = Literal["SIAP", "PERLU_PERBAIKAN", "TERHAMBAT"]
SirenCheckStatus = Literal["NORMAL", "TERGANGGU", "BELUM_TERPASANG"]


class DrillScheduleOut(BaseModel):
    drill_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    coordinator_id: int
    coordinator_name: str | None = None
    assembly_point_id: int
    assembly_point_name: str | None = None
    title: str
    scheduled_at: datetime
    golden_time_minutes: int
    target_participants: int | None
    drill_status: DrillStatus
    attendance_count: int = 0
    on_time_count: int = 0
    on_time_percentage: float = 0.0
    created_at: datetime


class DrillScheduleListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[DrillScheduleOut]


class DrillScheduleCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    assembly_point_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=150)
    scheduled_at: datetime
    golden_time_minutes: int = Field(..., gt=0, le=300)
    target_participants: int | None = Field(default=None, ge=0)
    drill_status: DrillStatus = "PLANNED"


class DrillScheduleUpdateRequest(BaseModel):
    assembly_point_id: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=150)
    scheduled_at: datetime | None = None
    golden_time_minutes: int | None = Field(default=None, gt=0, le=300)
    target_participants: int | None = Field(default=None, ge=0)
    drill_status: DrillStatus | None = None


class DrillAttendanceOut(BaseModel):
    attendance_id: int
    drill_id: int
    resident_id: int | None
    participant_name: str
    started_at: datetime | None
    arrived_at: datetime
    travel_minutes: float | None
    is_on_time: bool
    recorded_by: int
    recorded_by_name: str | None = None


class DrillAttendanceListResponse(BaseModel):
    total: int
    drill_id: int
    golden_time_minutes: int
    on_time_count: int
    late_count: int
    on_time_percentage: float
    items: list[DrillAttendanceOut]


class DrillAttendanceCreateRequest(BaseModel):
    resident_id: int | None = Field(default=None, ge=1)
    participant_name: str | None = Field(default=None, max_length=120)
    started_at: datetime | None = None
    arrived_at: datetime
    travel_minutes: float | None = Field(default=None, ge=0.0)


class DrillRecapNagariItemOut(BaseModel):
    nagari_id: str
    nagari_name: str
    das_id: str
    total_drills: int
    completed_drills: int
    total_participants: int
    on_time_participants: int
    on_time_percentage: float
    readiness_reports_count: int
    is_active_nagari: bool


class DrillRecapResponse(BaseModel):
    mov_target_percentage: float = 80.0
    total_drills: int
    total_participants: int
    on_time_participants: int
    overall_on_time_percentage: float
    active_nagaris_count: int
    total_nagaris_in_scope: int
    nagari_activity_percentage: float
    per_nagari: list[DrillRecapNagariItemOut]


class ReadinessReportOut(BaseModel):
    readiness_report_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    submitted_by: int
    submitted_by_name: str | None = None
    period_year: int
    period_month: int
    route_check_status: RouteCheckStatus
    siren_check_status: SirenCheckStatus
    volunteer_ready_count: int
    summary_notes: str | None
    submitted_at: datetime


class ReadinessReportListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ReadinessReportOut]


class ReadinessReportCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    period_year: int = Field(..., ge=2026, le=2100)
    period_month: int = Field(..., ge=1, le=12)
    route_check_status: RouteCheckStatus
    siren_check_status: SirenCheckStatus
    volunteer_ready_count: int = Field(default=0, ge=0)
    summary_notes: str | None = None


class ReadinessReportUpdateRequest(BaseModel):
    route_check_status: RouteCheckStatus | None = None
    siren_check_status: SirenCheckStatus | None = None
    volunteer_ready_count: int | None = Field(default=None, ge=0)
    summary_notes: str | None = None
