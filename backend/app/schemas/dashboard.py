from datetime import datetime
from typing import Literal

from pydantic import BaseModel

RiskLevel = Literal["NORMAL", "WASPADA", "SIAGA", "AWAS"]


class StationAvailabilityKPI(BaseModel):
    total: int
    online: int
    offline: int
    flatline: int
    maintenance: int
    availability_pct: float


class SirenAvailabilityKPI(BaseModel):
    total: int
    online: int
    offline: int
    maintenance: int
    online_pct: float


class SpreadTimeKPI(BaseModel):
    avg_spread_minutes: float
    sample_count: int
    target_minutes: float = 5.0


class FalseAlarmRatioKPI(BaseModel):
    false_alarm_count: int
    total_alerts: int
    false_alarm_pct: float
    target_pct: float = 10.0


class NagariActivityKPI(BaseModel):
    active_nagaris: int
    total_nagaris: int
    activity_pct: float
    target_pct: float = 80.0


class DashboardKPIs(BaseModel):
    station_availability: StationAvailabilityKPI
    siren_availability: SirenAvailabilityKPI
    spread_time: SpreadTimeKPI
    false_alarm_ratio: FalseAlarmRatioKPI
    nagari_activity: NagariActivityKPI


class DasStatusItem(BaseModel):
    das_id: str
    das_name: str
    url_slug: str
    risk_level: RiskLevel
    active_alert_count: int
    pending_alert_count: int
    station_online: int
    station_total: int
    siren_online: int
    siren_total: int
    latest_max_rain_mm: float | None = None
    latest_max_water_cm: float | None = None


class DeliveryChannelStatItem(BaseModel):
    channel: str
    queued: int
    sent: int
    delivered: int
    acked: int
    failed: int
    total: int


class AlertTrendItem(BaseModel):
    date: str
    total_alerts: int
    awas_count: int
    siaga_count: int
    waspada_count: int
    false_alarm_count: int


class QueueSummary(BaseModel):
    pending_alerts_count: int
    pending_upstream_reports_count: int
    verified_upstream_reports_count: int


class DashboardSummaryResponse(BaseModel):
    generated_at: datetime
    date_from: datetime
    date_to: datetime
    das_id: str | None = None
    nagari_id: str | None = None
    kpis: DashboardKPIs
    das_statuses: list[DasStatusItem]
    delivery_channel_stats: list[DeliveryChannelStatItem]
    alert_trends: list[AlertTrendItem]
    queue_summary: QueueSummary
