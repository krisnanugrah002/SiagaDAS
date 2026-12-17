from decimal import Decimal
from typing import Literal

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SiagaDASException
from app.models import DeviceToken, Station, ThresholdVersion

AlertLevelLiteral = Literal["NORMAL", "WASPADA", "SIAGA", "AWAS"]


async def get_verified_station_for_token(
    db: AsyncSession,
    station_code: str,
    device_token: DeviceToken,
) -> Station:
    """Memastikan station_code terdaftar dan cocok dengan pemilik device_token."""
    station = (
        await db.execute(select(Station).where(Station.station_code == station_code))
    ).scalar_one_or_none()
    if station is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Titik pantau '{station_code}' tidak ditemukan.",
        )

    if device_token.station_code != station.station_code:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="STATION_TOKEN_MISMATCH",
            message=(
                f"Token perangkat tidak berwenang untuk stasiun '{station.station_code}'."
            ),
            details={
                "token_station_code": device_token.station_code,
                "requested_station_code": station.station_code,
            },
        )

    return station


async def get_active_threshold(
    db: AsyncSession,
    station_code: str,
) -> ThresholdVersion | None:
    """Mengambil versi ambang batas aktif untuk suatu stasiun."""
    stmt = (
        select(ThresholdVersion)
        .where(
            ThresholdVersion.station_code == station_code,
            ThresholdVersion.is_active.is_(True),
        )
        .order_by(ThresholdVersion.version_no.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def evaluate_telemetry_level(
    rainfall_mm: Decimal,
    water_level_cm: Decimal,
    threshold: ThresholdVersion | None,
) -> AlertLevelLiteral:
    """Mengevaluasi level peringatan tertinggi berdasarkan ambang curah hujan dan TMA."""
    if threshold is None:
        return "NORMAL"

    if rainfall_mm >= threshold.awas_rain_mm or water_level_cm >= threshold.awas_water_cm:
        return "AWAS"
    if rainfall_mm >= threshold.siaga_rain_mm or water_level_cm >= threshold.siaga_water_cm:
        return "SIAGA"
    if rainfall_mm >= threshold.waspada_rain_mm or water_level_cm >= threshold.waspada_water_cm:
        return "WASPADA"
    return "NORMAL"


def determine_exceeded_metric(
    rainfall_mm: Decimal,
    water_level_cm: Decimal,
    threshold: ThresholdVersion | None,
) -> Literal["RAINFALL", "WATER_LEVEL", "BOTH"]:
    """Menentukan metrik yang melewati ambang batas minimal WASPADA."""
    if threshold is None:
        return "BOTH"
    rain_exceeded = rainfall_mm >= threshold.waspada_rain_mm
    water_exceeded = water_level_cm >= threshold.waspada_water_cm
    if rain_exceeded and water_exceeded:
        return "BOTH"
    if rain_exceeded:
        return "RAINFALL"
    if water_exceeded:
        return "WATER_LEVEL"
    return "BOTH"
