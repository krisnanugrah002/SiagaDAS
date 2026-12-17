from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_device_token
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import DeviceToken, Telemetry
from app.schemas.telemetry import TelemetryCreateRequest, TelemetryCreateResponse
from app.services.threshold_eval import (
    evaluate_telemetry_level,
    get_active_threshold,
    get_verified_station_for_token,
)

router = APIRouter(prefix="/telemetry", tags=["Telemetri"])


@router.post("", response_model=TelemetryCreateResponse, status_code=status.HTTP_201_CREATED)
async def ingest_telemetry(
    payload: TelemetryCreateRequest,
    device_token: DeviceToken = Depends(get_device_token),
    db: AsyncSession = Depends(get_db),
) -> TelemetryCreateResponse:
    """Menerima telemetri tunggal real-time dari titik pantau sensor."""
    station = await get_verified_station_for_token(db, payload.station_code, device_token)
    threshold = await get_active_threshold(db, station.station_code)
    evaluated_level = evaluate_telemetry_level(
        rainfall_mm=payload.rainfall_mm,
        water_level_cm=payload.water_level_cm,
        threshold=threshold,
    )

    ingested_at = datetime.now(timezone.utc)
    record = Telemetry(
        station_code=station.station_code,
        recorded_at=payload.recorded_at,
        rainfall_mm=payload.rainfall_mm,
        water_level_cm=payload.water_level_cm,
        battery_pct=payload.battery_pct,
        buffered=payload.buffered,
        local_alarm_triggered=payload.local_alarm_triggered,
        is_anomaly_flag=False,
        ingested_at=ingested_at,
    )
    db.add(record)

    station.health_status = "ONLINE"
    station.last_seen_at = ingested_at
    if payload.battery_pct is not None:
        station.battery_pct = payload.battery_pct

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_RECORD",
            message=(
                f"Rekaman telemetri untuk stasiun '{payload.station_code}' pada "
                f"{payload.recorded_at.isoformat()} sudah tersimpan."
            ),
        ) from exc

    await db.refresh(record)

    return TelemetryCreateResponse(
        status="ACCEPTED",
        telemetry_id=record.telemetry_id,
        station_code=record.station_code,
        recorded_at=record.recorded_at,
        is_anomaly_flag=record.is_anomaly_flag,
        evaluated_level=evaluated_level,
        alert_id=None,
        ingested_at=record.ingested_at,
    )
