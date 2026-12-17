from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import status
from sqlalchemy import and_, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SiagaDASException
from app.models import (
    Alert,
    AlertDelivery,
    Das,
    Nagari,
    ReadinessReport,
    Siren,
    Station,
    Telemetry,
    UpstreamReport,
)
from app.schemas.dashboard import (
    AlertTrendItem,
    DasStatusItem,
    DashboardKPIs,
    DashboardSummaryResponse,
    DeliveryChannelStatItem,
    FalseAlarmRatioKPI,
    NagariActivityKPI,
    QueueSummary,
    RiskLevel,
    SirenAvailabilityKPI,
    SpreadTimeKPI,
    StationAvailabilityKPI,
)

WIB_TZ = timezone(timedelta(hours=7), name="WIB")
RISK_PRIORITY: dict[str, int] = {"NORMAL": 0, "WASPADA": 1, "SIAGA": 2, "AWAS": 3}
DEFAULT_CHANNELS: tuple[str, ...] = ("WHATSAPP", "SIREN", "WEB", "SMS_MOCK")
SENT_DELIVERY_STATUSES = {"SENT", "DELIVERED", "ACKED"}
ACTIVE_ALERT_STATUSES = {"PENDING", "CONFIRMED", "FAILSAFE_SENT", "AUTO_SENT"}


def _parse_iso_boundary(raw_value: str, *, end_of_day: bool) -> datetime:
    cleaned = raw_value.strip()
    if len(cleaned) == 10 and "T" not in cleaned and " " not in cleaned:
        try:
            parsed_date = date.fromisoformat(cleaned)
        except ValueError as exc:
            raise SiagaDASException(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="VALIDATION_ERROR",
                message=f"Format tanggal '{raw_value}' tidak valid (gunakan ISO-8601 atau YYYY-MM-DD).",
            ) from exc
        boundary_time = time(23, 59, 59, 999999) if end_of_day else time(0, 0, 0, 0)
        return datetime.combine(parsed_date, boundary_time, tzinfo=WIB_TZ).astimezone(timezone.utc)

    normalized = cleaned.replace("Z", "+00:00")
    try:
        parsed_dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise SiagaDASException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="VALIDATION_ERROR",
            message=f"Format waktu '{raw_value}' tidak valid (gunakan ISO-8601).",
        ) from exc

    if parsed_dt.tzinfo is None:
        return parsed_dt.replace(tzinfo=WIB_TZ).astimezone(timezone.utc)
    return parsed_dt.astimezone(timezone.utc)


def resolve_dashboard_date_range(
    date_from_raw: str | None,
    date_to_raw: str | None,
) -> tuple[datetime, datetime]:
    """Menentukan rentang waktu dashboard (default 30 hari terakhir hingga saat ini)."""
    now = datetime.now(timezone.utc)
    date_to = _parse_iso_boundary(date_to_raw, end_of_day=True) if date_to_raw else now
    date_from = (
        _parse_iso_boundary(date_from_raw, end_of_day=False)
        if date_from_raw
        else (date_to - timedelta(days=30))
    )
    if date_from > date_to:
        raise SiagaDASException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="VALIDATION_ERROR",
            message="Parameter 'date_from' tidak boleh lebih besar daripada 'date_to'.",
        )
    return date_from, date_to


def _compute_spread_minutes(
    alerts: list[Alert],
    deliveries: list[AlertDelivery],
) -> SpreadTimeKPI:
    deliveries_by_alert: dict[int, list[AlertDelivery]] = defaultdict(list)
    for delivery in deliveries:
        deliveries_by_alert[delivery.alert_id].append(delivery)

    samples_minutes: list[float] = []
    for alert in alerts:
        alert_deliveries = [
            d
            for d in deliveries_by_alert.get(alert.alert_id, [])
            if d.delivery_status in SENT_DELIVERY_STATUSES
            and (d.sent_at is not None or d.delivered_or_acked_at is not None)
        ]
        if alert_deliveries:
            for d in alert_deliveries:
                dispatched_at = d.sent_at or d.delivered_or_acked_at
                if dispatched_at is not None:
                    diff_minutes = max(
                        0.0,
                        (dispatched_at - alert.triggered_at).total_seconds() / 60.0,
                    )
                    samples_minutes.append(diff_minutes)
        elif alert.confirmed_at is not None:
            diff_minutes = max(
                0.0,
                (alert.confirmed_at - alert.triggered_at).total_seconds() / 60.0,
            )
            samples_minutes.append(diff_minutes)

    avg_minutes = round(sum(samples_minutes) / len(samples_minutes), 2) if samples_minutes else 0.0
    return SpreadTimeKPI(
        avg_spread_minutes=avg_minutes,
        sample_count=len(samples_minutes),
    )


def _compute_delivery_channel_stats(deliveries: list[AlertDelivery]) -> list[DeliveryChannelStatItem]:
    buckets: dict[str, dict[str, int]] = {
        ch: {"QUEUED": 0, "SENT": 0, "DELIVERED": 0, "ACKED": 0, "FAILED": 0}
        for ch in DEFAULT_CHANNELS
    }
    for d in deliveries:
        if d.channel not in buckets:
            buckets[d.channel] = {"QUEUED": 0, "SENT": 0, "DELIVERED": 0, "ACKED": 0, "FAILED": 0}
        if d.delivery_status in buckets[d.channel]:
            buckets[d.channel][d.delivery_status] += 1

    result: list[DeliveryChannelStatItem] = []
    for channel, counts in buckets.items():
        total = sum(counts.values())
        result.append(
            DeliveryChannelStatItem(
                channel=channel,
                queued=counts["QUEUED"],
                sent=counts["SENT"],
                delivered=counts["DELIVERED"],
                acked=counts["ACKED"],
                failed=counts["FAILED"],
                total=total,
            )
        )
    return result


def _compute_alert_trends(alerts: list[Alert]) -> list[AlertTrendItem]:
    daily: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "awas": 0, "siaga": 0, "waspada": 0, "false_alarm": 0}
    )
    for alert in alerts:
        day_key = alert.triggered_at.astimezone(WIB_TZ).date().isoformat()
        bucket = daily[day_key]
        bucket["total"] += 1
        if alert.alert_level == "AWAS":
            bucket["awas"] += 1
        elif alert.alert_level == "SIAGA":
            bucket["siaga"] += 1
        elif alert.alert_level == "WASPADA":
            bucket["waspada"] += 1
        if alert.is_false_alarm:
            bucket["false_alarm"] += 1

    return [
        AlertTrendItem(
            date=day_key,
            total_alerts=vals["total"],
            awas_count=vals["awas"],
            siaga_count=vals["siaga"],
            waspada_count=vals["waspada"],
            false_alarm_count=vals["false_alarm"],
        )
        for day_key, vals in sorted(daily.items())
    ]


async def build_dashboard_summary(
    db: AsyncSession,
    *,
    das_id: str | None,
    nagari_id: str | None,
    date_from: datetime,
    date_to: datetime,
) -> DashboardSummaryResponse:
    """Mengagregasi metrik KPI, status 3 DAS, pengiriman kanal, dan tren dari PostgreSQL."""
    # 1. Daftar DAS & Nagari sesuai scope
    das_stmt = select(Das).where(Das.is_active.is_(True)).order_by(Das.das_id.asc())
    if das_id:
        das_stmt = das_stmt.where(Das.das_id == das_id)
    das_rows = (await db.execute(das_stmt)).scalars().all()

    nagari_stmt = select(Nagari).where(Nagari.is_active.is_(True)).order_by(Nagari.nagari_id.asc())
    if das_id:
        nagari_stmt = nagari_stmt.where(Nagari.das_id == das_id)
    if nagari_id:
        nagari_stmt = nagari_stmt.where(Nagari.nagari_id == nagari_id)
    nagari_rows = (await db.execute(nagari_stmt)).scalars().all()
    scoped_nagari_ids = [n.nagari_id for n in nagari_rows]

    # 2. Titik Pantau (t_station)
    station_stmt = select(Station).where(Station.is_active.is_(True))
    if das_id:
        station_stmt = station_stmt.where(Station.das_id == das_id)
    if nagari_id:
        station_stmt = station_stmt.where(Station.nagari_id == nagari_id)
    stations = (await db.execute(station_stmt)).scalars().all()

    st_online = sum(1 for s in stations if s.health_status == "ONLINE")
    st_offline = sum(1 for s in stations if s.health_status == "OFFLINE")
    st_flatline = sum(1 for s in stations if s.health_status == "FLATLINE")
    st_maint = sum(1 for s in stations if s.health_status == "MAINTENANCE")
    st_total = len(stations)
    station_kpi = StationAvailabilityKPI(
        total=st_total,
        online=st_online,
        offline=st_offline,
        flatline=st_flatline,
        maintenance=st_maint,
        availability_pct=round((st_online / st_total) * 100.0, 1) if st_total > 0 else 0.0,
    )

    # 3. Sirene (t_siren)
    siren_stmt = (
        select(Siren, Nagari.das_id)
        .join(Nagari, Siren.nagari_id == Nagari.nagari_id)
        .where(Siren.is_active.is_(True))
    )
    if das_id:
        siren_stmt = siren_stmt.where(Nagari.das_id == das_id)
    if nagari_id:
        siren_stmt = siren_stmt.where(Siren.nagari_id == nagari_id)
    siren_rows = (await db.execute(siren_stmt)).all()

    srn_online = sum(1 for srn, _ in siren_rows if srn.online_status == "ONLINE")
    srn_offline = sum(1 for srn, _ in siren_rows if srn.online_status == "OFFLINE")
    srn_maint = sum(1 for srn, _ in siren_rows if srn.online_status == "MAINTENANCE")
    srn_total = len(siren_rows)
    siren_kpi = SirenAvailabilityKPI(
        total=srn_total,
        online=srn_online,
        offline=srn_offline,
        maintenance=srn_maint,
        online_pct=round((srn_online / srn_total) * 100.0, 1) if srn_total > 0 else 0.0,
    )

    # 4. Peringatan (t_alert) & Pengiriman (t_alert_delivery) dalam rentang waktu
    alert_stmt = select(Alert).where(
        Alert.triggered_at >= date_from,
        Alert.triggered_at <= date_to,
    )
    if das_id:
        alert_stmt = alert_stmt.where(Alert.das_id == das_id)
    if nagari_id:
        alert_stmt = alert_stmt.where(Alert.nagari_id == nagari_id)
    alerts = (await db.execute(alert_stmt.order_by(Alert.triggered_at.asc()))).scalars().all()

    alert_ids = [a.alert_id for a in alerts]
    deliveries: list[AlertDelivery] = []
    if alert_ids:
        deliveries = (
            await db.execute(select(AlertDelivery).where(AlertDelivery.alert_id.in_(alert_ids)))
        ).scalars().all()

    spread_kpi = _compute_spread_minutes(alerts, deliveries)

    false_alarm_count = sum(1 for a in alerts if a.is_false_alarm)
    total_alerts = len(alerts)
    false_alarm_kpi = FalseAlarmRatioKPI(
        false_alarm_count=false_alarm_count,
        total_alerts=total_alerts,
        false_alarm_pct=round((false_alarm_count / total_alerts) * 100.0, 1)
        if total_alerts > 0
        else 0.0,
    )

    # 5. Keaktifan Nagari (t_readiness_report)
    active_nagari_count = 0
    if scoped_nagari_ids:
        active_nagari_count = int(
            (
                await db.execute(
                    select(func.count(distinct(ReadinessReport.nagari_id))).where(
                        ReadinessReport.nagari_id.in_(scoped_nagari_ids),
                        ReadinessReport.submitted_at >= date_from,
                        ReadinessReport.submitted_at <= date_to,
                    )
                )
            ).scalar_one()
            or 0
        )
    total_nagaris = len(scoped_nagari_ids)
    nagari_kpi = NagariActivityKPI(
        active_nagaris=active_nagari_count,
        total_nagaris=total_nagaris,
        activity_pct=round((active_nagari_count / total_nagaris) * 100.0, 1)
        if total_nagaris > 0
        else 0.0,
    )

    # 6. Bacaan telemetri terbaru per stasiun untuk status 3 DAS
    station_codes = [s.station_code for s in stations]
    latest_telemetry_by_station: dict[str, Telemetry] = {}
    if station_codes:
        latest_sub = (
            select(Telemetry.station_code, func.max(Telemetry.recorded_at).label("max_ts"))
            .where(Telemetry.station_code.in_(station_codes))
            .group_by(Telemetry.station_code)
            .subquery()
        )
        latest_rows = (
            await db.execute(
                select(Telemetry).join(
                    latest_sub,
                    and_(
                        Telemetry.station_code == latest_sub.c.station_code,
                        Telemetry.recorded_at == latest_sub.c.max_ts,
                    ),
                )
            )
        ).scalars().all()
        for row in latest_rows:
            latest_telemetry_by_station[row.station_code] = row

    # Alert aktif saat ini (unresolved) untuk status risiko tiap DAS
    unresolved_stmt = select(Alert).where(
        Alert.resolved_at.is_(None),
        Alert.is_false_alarm.is_(False),
        Alert.confirmation_status.in_(ACTIVE_ALERT_STATUSES),
    )
    if das_id:
        unresolved_stmt = unresolved_stmt.where(Alert.das_id == das_id)
    if nagari_id:
        unresolved_stmt = unresolved_stmt.where(Alert.nagari_id == nagari_id)
    unresolved_alerts = (await db.execute(unresolved_stmt)).scalars().all()

    das_statuses: list[DasStatusItem] = []
    for das in das_rows:
        das_stations = [s for s in stations if s.das_id == das.das_id]
        das_sirens = [srn for srn, srn_das_id in siren_rows if srn_das_id == das.das_id]
        das_active_alerts = [a for a in unresolved_alerts if a.das_id == das.das_id]

        highest_risk: RiskLevel = "NORMAL"
        for a in das_active_alerts:
            if RISK_PRIORITY.get(a.alert_level, 0) > RISK_PRIORITY[highest_risk]:
                highest_risk = a.alert_level  # type: ignore[assignment]

        das_tel = [
            latest_telemetry_by_station[s.station_code]
            for s in das_stations
            if s.station_code in latest_telemetry_by_station
        ]
        max_rain = max((float(t.rainfall_mm) for t in das_tel), default=None)
        max_water = max((float(t.water_level_cm) for t in das_tel), default=None)

        das_statuses.append(
            DasStatusItem(
                das_id=das.das_id,
                das_name=das.das_name,
                url_slug=das.url_slug,
                risk_level=highest_risk,
                active_alert_count=len(das_active_alerts),
                pending_alert_count=sum(
                    1 for a in das_active_alerts if a.confirmation_status == "PENDING"
                ),
                station_online=sum(1 for s in das_stations if s.health_status == "ONLINE"),
                station_total=len(das_stations),
                siren_online=sum(1 for srn in das_sirens if srn.online_status == "ONLINE"),
                siren_total=len(das_sirens),
                latest_max_rain_mm=max_rain,
                latest_max_water_cm=max_water,
            )
        )

    # 7. Antrean validasi & laporan hulu dalam scope + rentang waktu
    upstream_stmt = select(UpstreamReport).where(
        UpstreamReport.reported_at >= date_from,
        UpstreamReport.reported_at <= date_to,
    )
    if scoped_nagari_ids:
        upstream_stmt = upstream_stmt.where(UpstreamReport.nagari_id.in_(scoped_nagari_ids))
    elif das_id or nagari_id:
        upstream_stmt = upstream_stmt.where(UpstreamReport.upstream_report_id == -1)
    upstream_rows = (await db.execute(upstream_stmt)).scalars().all()

    pending_alerts_count = sum(
        1 for a in unresolved_alerts if a.confirmation_status == "PENDING"
    )
    queue_summary = QueueSummary(
        pending_alerts_count=pending_alerts_count,
        pending_upstream_reports_count=sum(
            1 for r in upstream_rows if r.validation_status == "PENDING"
        ),
        verified_upstream_reports_count=sum(
            1 for r in upstream_rows if r.validation_status == "VERIFIED"
        ),
    )

    return DashboardSummaryResponse(
        generated_at=datetime.now(timezone.utc),
        date_from=date_from,
        date_to=date_to,
        das_id=das_id,
        nagari_id=nagari_id,
        kpis=DashboardKPIs(
            station_availability=station_kpi,
            siren_availability=siren_kpi,
            spread_time=spread_kpi,
            false_alarm_ratio=false_alarm_kpi,
            nagari_activity=nagari_kpi,
        ),
        das_statuses=das_statuses,
        delivery_channel_stats=_compute_delivery_channel_stats(deliveries),
        alert_trends=_compute_alert_trends(alerts),
        queue_summary=queue_summary,
    )
