import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import Station, Telemetry

logger = logging.getLogger("siagadas.station_health")


@dataclass(frozen=True, slots=True)
class HealthCheckSummary:
    """Ringkasan hasil eksekusi job kesehatan titik pantau."""

    marked_offline: list[str]
    marked_flatline: list[str]


async def run_station_health_check(
    db: AsyncSession,
    now: datetime | None = None,
    offline_timeout_minutes: int | None = None,
    flatline_window: int | None = None,
) -> HealthCheckSummary:
    """Mendeteksi titik OFFLINE (> 15 menit tanpa data) dan anomali FLATLINE (nilai identik berulang)."""
    current_time = now or datetime.now(timezone.utc)
    timeout_minutes = (
        offline_timeout_minutes
        if offline_timeout_minutes is not None
        else settings.OFFLINE_TIMEOUT_MINUTES
    )
    window_size = (
        flatline_window if flatline_window is not None else settings.FLATLINE_CONSECUTIVE_COUNT
    )
    offline_cutoff = current_time - timedelta(minutes=timeout_minutes)

    stations = (
        await db.execute(select(Station).where(Station.is_active.is_(True)))
    ).scalars().all()

    marked_offline: list[str] = []
    marked_flatline: list[str] = []

    for station in stations:
        # Stasiun yang sedang MAINTENANCE tidak ditimpa otomatis
        if station.health_status == "MAINTENANCE":
            continue

        # 1. Deteksi OFFLINE jika melewati batas menit tanpa kiriman baru
        if station.last_seen_at is not None and station.last_seen_at < offline_cutoff:
            if station.health_status != "OFFLINE":
                station.health_status = "OFFLINE"
                marked_offline.append(station.station_code)
            continue

        # 2. Deteksi FLATLINE pada stasiun aktif (ONLINE atau sudah FLATLINE)
        if station.health_status in {"ONLINE", "FLATLINE"} and window_size >= 2:
            latest_rows = (
                await db.execute(
                    select(Telemetry)
                    .where(Telemetry.station_code == station.station_code)
                    .order_by(Telemetry.recorded_at.desc(), Telemetry.telemetry_id.desc())
                    .limit(window_size)
                )
            ).scalars().all()

            if len(latest_rows) == window_size:
                pairs = {(row.rainfall_mm, row.water_level_cm) for row in latest_rows}
                if len(pairs) == 1:
                    rain_val, water_val = next(iter(pairs))
                    is_dry_zero = rain_val == Decimal("0") and water_val == Decimal("0")
                    if not is_dry_zero:
                        for row in latest_rows:
                            row.is_anomaly_flag = True
                        if station.health_status != "FLATLINE":
                            station.health_status = "FLATLINE"
                            marked_flatline.append(station.station_code)

    await db.commit()
    return HealthCheckSummary(
        marked_offline=marked_offline,
        marked_flatline=marked_flatline,
    )


async def station_health_worker_loop(interval_seconds: int | None = None) -> None:
    """Loop background worker periodik untuk memeriksa kesehatan 42 titik pantau."""
    sleep_seconds = (
        interval_seconds
        if interval_seconds is not None
        else settings.HEALTH_CHECK_INTERVAL_SECONDS
    )
    while True:
        try:
            async with AsyncSessionLocal() as session:
                await run_station_health_check(session)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Gagal menjalankan background check kesehatan titik pantau.")
        await asyncio.sleep(sleep_seconds)
