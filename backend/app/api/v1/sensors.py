from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, get_device_token, get_optional_sensor_reader
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Das, DeviceToken, Nagari, Station
from app.schemas.telemetry import (
    DasSummaryItem,
    SensorListResponse,
    StationConfigResponse,
    StationListItem,
    ThresholdConfigOut,
)
from app.services.threshold_eval import get_active_threshold, get_verified_station_for_token

router = APIRouter(prefix="/sensors", tags=["Sensor & Konfigurasi"])


@router.get("", response_model=SensorListResponse, status_code=status.HTTP_200_OK)
async def list_sensors(
    _reader: AuthenticatedUser | DeviceToken | None = Depends(get_optional_sensor_reader),
    db: AsyncSession = Depends(get_db),
) -> SensorListResponse:
    """Mengambil daftar 3 DAS dan seluruh titik pantau aktif untuk peta OSM."""
    das_rows = (
        await db.execute(select(Das).where(Das.is_active.is_(True)).order_by(Das.das_id))
    ).scalars().all()
    station_rows = (
        await db.execute(
            select(Station).where(Station.is_active.is_(True)).order_by(Station.station_code)
        )
    ).scalars().all()

    return SensorListResponse(
        das_list=[DasSummaryItem(das_id=d.das_id, das_name=d.das_name) for d in das_rows],
        stations=[
            StationListItem(
                station_code=s.station_code,
                das_id=s.das_id,
                nagari_id=s.nagari_id,
                station_name=s.station_name,
                position_zone=s.position_zone,
                latitude=float(s.latitude),
                longitude=float(s.longitude),
                health_status=s.health_status,
                battery_pct=s.battery_pct,
            )
            for s in station_rows
        ],
    )


@router.get(
    "/{station_code}/config",
    response_model=StationConfigResponse,
    status_code=status.HTTP_200_OK,
)
async def get_station_config(
    station_code: str,
    device_token: DeviceToken = Depends(get_device_token),
    db: AsyncSession = Depends(get_db),
) -> StationConfigResponse:
    """Mengambil konfigurasi titik pantau dan ambang batas aktif (cache lokal simulator)."""
    station = await get_verified_station_for_token(db, station_code, device_token)

    nagari = (
        await db.execute(select(Nagari).where(Nagari.nagari_id == station.nagari_id))
    ).scalar_one_or_none()
    if nagari is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Nagari '{station.nagari_id}' untuk stasiun '{station.station_code}' tidak ditemukan.",
        )

    threshold = await get_active_threshold(db, station.station_code)
    threshold_out = (
        ThresholdConfigOut(
            threshold_version_id=threshold.threshold_version_id,
            version_no=threshold.version_no,
            waspada_rain_mm=float(threshold.waspada_rain_mm),
            siaga_rain_mm=float(threshold.siaga_rain_mm),
            awas_rain_mm=float(threshold.awas_rain_mm),
            waspada_water_cm=float(threshold.waspada_water_cm),
            siaga_water_cm=float(threshold.siaga_water_cm),
            awas_water_cm=float(threshold.awas_water_cm),
            effective_from=threshold.effective_from,
        )
        if threshold is not None
        else None
    )

    return StationConfigResponse(
        station_code=station.station_code,
        das_id=station.das_id,
        nagari_id=station.nagari_id,
        nagari_name=nagari.nagari_name,
        position_zone=station.position_zone,
        latitude=float(station.latitude),
        longitude=float(station.longitude),
        health_status=station.health_status,
        threshold=threshold_out,
        offline_timeout_minutes=15,
        recommended_interval_seconds=10,
    )
