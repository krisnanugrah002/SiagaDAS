from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    Alert,
    AlertStation,
    Nagari,
    Station,
    Telemetry,
    ThresholdVersion,
    UpstreamReport,
)
from app.services.threshold_eval import (
    AlertLevelLiteral,
    determine_exceeded_metric,
    evaluate_telemetry_level,
    get_active_threshold,
)

LEVEL_RANK: dict[str, int] = {
    "NORMAL": 0,
    "WASPADA": 1,
    "SIAGA": 2,
    "AWAS": 3,
}


@dataclass(frozen=True, slots=True)
class ValidationOutcome:
    """Hasil evaluasi mesin validasi silang multi-sensor."""

    is_anomaly_flag: bool
    alert_id: int | None


def _build_cap_identifier(prefix: str, das_id: str) -> str:
    """Menghasilkan cap_identifier unik maksimal 80 karakter."""
    return f"urn:siagadas:{prefix}:{das_id}:{uuid4().hex[:12]}"


async def _attach_alert_station_if_missing(
    db: AsyncSession,
    alert_id: int,
    station_code: str,
    telemetry_id: int,
    threshold_version_id: int,
    exceeded_metric: str,
) -> None:
    """Menambahkan bukti stasiun ke t_alert_station tanpa duplikasi telemetry_id."""
    existing = (
        await db.execute(
            select(AlertStation).where(
                AlertStation.alert_id == alert_id,
                AlertStation.telemetry_id == telemetry_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            AlertStation(
                alert_id=alert_id,
                station_code=station_code,
                telemetry_id=telemetry_id,
                threshold_version_id=threshold_version_id,
                exceeded_metric=exceeded_metric,
            )
        )


async def _find_supporting_stations(
    db: AsyncSession,
    current_station: Station,
    recorded_at: datetime,
    window_minutes: int,
) -> list[tuple[Station, Telemetry, ThresholdVersion, AlertLevelLiteral]]:
    """Mencari stasiun lain di DAS yang sama dengan bacaan >= SIAGA dalam jendela waktu."""
    window_start = recorded_at - timedelta(minutes=window_minutes)
    other_stations = (
        await db.execute(
            select(Station).where(
                Station.das_id == current_station.das_id,
                Station.station_code != current_station.station_code,
                Station.is_active.is_(True),
            )
        )
    ).scalars().all()

    supporting: list[tuple[Station, Telemetry, ThresholdVersion, AlertLevelLiteral]] = []
    for other in other_stations:
        latest_tel = (
            await db.execute(
                select(Telemetry)
                .where(
                    Telemetry.station_code == other.station_code,
                    Telemetry.recorded_at >= window_start,
                    Telemetry.recorded_at <= recorded_at,
                )
                .order_by(Telemetry.recorded_at.desc(), Telemetry.telemetry_id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_tel is None:
            continue

        other_threshold = await get_active_threshold(db, other.station_code)
        if other_threshold is None:
            continue

        other_level = evaluate_telemetry_level(
            rainfall_mm=latest_tel.rainfall_mm,
            water_level_cm=latest_tel.water_level_cm,
            threshold=other_threshold,
        )
        if LEVEL_RANK[other_level] >= LEVEL_RANK["SIAGA"]:
            supporting.append((other, latest_tel, other_threshold, other_level))

    return supporting


async def _find_verified_upstream_reports(
    db: AsyncSession,
    das_id: str,
    recorded_at: datetime,
    window_minutes: int,
) -> list[UpstreamReport]:
    """Mencari laporan kondisi hulu VERIFIED (non-AMAN) pada DAS yang sama dalam jendela waktu."""
    window_start = recorded_at - timedelta(minutes=window_minutes)
    window_end = recorded_at + timedelta(minutes=1)
    stmt = (
        select(UpstreamReport)
        .join(Nagari, UpstreamReport.nagari_id == Nagari.nagari_id)
        .where(
            Nagari.das_id == das_id,
            UpstreamReport.validation_status == "VERIFIED",
            UpstreamReport.category != "AMAN",
            UpstreamReport.reported_at >= window_start,
            UpstreamReport.reported_at <= window_end,
        )
        .order_by(UpstreamReport.reported_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def process_telemetry_cross_validation(
    db: AsyncSession,
    station: Station,
    telemetry_record: Telemetry,
    threshold: ThresholdVersion | None,
    evaluated_level: AlertLevelLiteral,
    triggered_at: datetime | None = None,
) -> ValidationOutcome:
    """Menjalankan Mesin Validasi Silang Multi-Sensor pada telemetri real-time."""
    if evaluated_level == "NORMAL" or threshold is None:
        return ValidationOutcome(is_anomaly_flag=False, alert_id=None)

    now_ts = triggered_at or datetime.now(timezone.utc)
    exceeded_metric = determine_exceeded_metric(
        telemetry_record.rainfall_mm, telemetry_record.water_level_cm, threshold
    )

    # 1. Level WASPADA -> AUTO_WASPADA / AUTO_SENT (sirine tetap diam)
    if evaluated_level == "WASPADA":
        active_alert = (
            await db.execute(
                select(Alert)
                .where(
                    Alert.das_id == station.das_id,
                    Alert.resolved_at.is_(None),
                    Alert.confirmation_status.in_(
                        ["AUTO_SENT", "PENDING", "CONFIRMED", "FAILSAFE_SENT"]
                    ),
                )
                .order_by(Alert.triggered_at.desc(), Alert.alert_id.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        if active_alert is not None:
            await _attach_alert_station_if_missing(
                db,
                active_alert.alert_id,
                station.station_code,
                telemetry_record.telemetry_id,
                threshold.threshold_version_id,
                exceeded_metric,
            )
            return ValidationOutcome(is_anomaly_flag=False, alert_id=active_alert.alert_id)

        waspada_alert = Alert(
            das_id=station.das_id,
            nagari_id=station.nagari_id,
            alert_level="WASPADA",
            source_type="AUTO_WASPADA",
            confirmation_status="AUTO_SENT",
            validation_summary={
                "trigger_station": station.station_code,
                "rainfall_mm": float(telemetry_record.rainfall_mm),
                "water_level_cm": float(telemetry_record.water_level_cm),
            },
            confirmation_deadline_at=None,
            cap_identifier=_build_cap_identifier("waspada", station.das_id),
            triggered_at=now_ts,
        )
        db.add(waspada_alert)
        await db.flush()

        await _attach_alert_station_if_missing(
            db,
            waspada_alert.alert_id,
            station.station_code,
            telemetry_record.telemetry_id,
            threshold.threshold_version_id,
            exceeded_metric,
        )
        return ValidationOutcome(is_anomaly_flag=False, alert_id=waspada_alert.alert_id)

    # 2. Level SIAGA / AWAS -> wajib validasi silang (minimal 2 sensor >= SIAGA atau 1 laporan hulu VERIFIED)
    supporting_stations = await _find_supporting_stations(
        db,
        current_station=station,
        recorded_at=telemetry_record.recorded_at,
        window_minutes=settings.CROSS_VALIDATION_WINDOW_MINUTES,
    )
    verified_reports = await _find_verified_upstream_reports(
        db,
        das_id=station.das_id,
        recorded_at=telemetry_record.recorded_at,
        window_minutes=settings.CROSS_VALIDATION_WINDOW_MINUTES,
    )

    if len(supporting_stations) == 0 and len(verified_reports) == 0:
        # Lonjakan 1 sensor saja tanpa dukungan -> tahan & tandai anomali
        telemetry_record.is_anomaly_flag = True
        return ValidationOutcome(is_anomaly_flag=True, alert_id=None)

    # Lolos validasi silang: tentukan level tertinggi dari sensor pemicu & pendukung
    highest_level: AlertLevelLiteral = evaluated_level
    for _st, _tel, _thr, sup_level in supporting_stations:
        if LEVEL_RANK[sup_level] > LEVEL_RANK[highest_level]:
            highest_level = sup_level

    # Cek apakah sudah ada alert aktif SIAGA/AWAS di DAS ini
    active_critical = (
        await db.execute(
            select(Alert)
            .where(
                Alert.das_id == station.das_id,
                Alert.resolved_at.is_(None),
                Alert.alert_level.in_(["SIAGA", "AWAS"]),
                Alert.confirmation_status.in_(["PENDING", "CONFIRMED", "FAILSAFE_SENT"]),
            )
            .order_by(Alert.triggered_at.desc(), Alert.alert_id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    summary_payload = {
        "window_minutes": settings.CROSS_VALIDATION_WINDOW_MINUTES,
        "trigger_station": station.station_code,
        "supporting_stations": [st.station_code for st, _t, _th, _lvl in supporting_stations],
        "verified_upstream_report_ids": [r.upstream_report_id for r in verified_reports],
    }

    target_alert: Alert | None = None
    if active_critical is not None:
        if LEVEL_RANK[active_critical.alert_level] >= LEVEL_RANK[highest_level]:
            target_alert = active_critical
            target_alert.validation_summary = summary_payload
        elif active_critical.confirmation_status == "PENDING":
            # Eskalasi antrean PENDING dari SIAGA -> AWAS
            active_critical.alert_level = highest_level
            active_critical.validation_summary = summary_payload
            target_alert = active_critical

    if target_alert is None:
        target_alert = Alert(
            das_id=station.das_id,
            nagari_id=station.nagari_id,
            alert_level=highest_level,
            source_type="MULTI_SENSOR",
            confirmation_status="PENDING",
            validation_summary=summary_payload,
            confirmation_deadline_at=now_ts + timedelta(seconds=settings.CONFIRMATION_DEADLINE_SECONDS),
            cap_identifier=_build_cap_identifier("multi", station.das_id),
            triggered_at=now_ts,
        )
        db.add(target_alert)
        await db.flush()

    await _attach_alert_station_if_missing(
        db,
        target_alert.alert_id,
        station.station_code,
        telemetry_record.telemetry_id,
        threshold.threshold_version_id,
        exceeded_metric,
    )
    for sup_st, sup_tel, sup_thr, _sup_lvl in supporting_stations:
        await _attach_alert_station_if_missing(
            db,
            target_alert.alert_id,
            sup_st.station_code,
            sup_tel.telemetry_id,
            sup_thr.threshold_version_id,
            determine_exceeded_metric(sup_tel.rainfall_mm, sup_tel.water_level_cm, sup_thr),
        )

    return ValidationOutcome(is_anomaly_flag=False, alert_id=target_alert.alert_id)
