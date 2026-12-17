from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import (
    AuthenticatedUser,
    get_device_token,
    get_optional_sensor_reader,
    require_permission,
)
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Das, DeviceToken, Nagari, Station, StationMaintenance, User
from app.schemas.telemetry import (
    DasSummaryItem,
    SensorListResponse,
    StationConfigResponse,
    StationListItem,
    StationMaintenanceCreateRequest,
    StationMaintenanceListResponse,
    StationMaintenanceOut,
    StationMaintenanceUpdateRequest,
    ThresholdConfigOut,
)
from app.services.threshold_eval import get_active_threshold, get_verified_station_for_token

router = APIRouter(prefix="/sensors", tags=["Sensor & Konfigurasi"])


def _to_maintenance_out(
    record: StationMaintenance,
    station: Station,
    technician_name: str,
) -> StationMaintenanceOut:
    """Mengonversi baris StationMaintenance + relasi menjadi schema respons."""
    return StationMaintenanceOut(
        maintenance_id=record.maintenance_id,
        station_code=record.station_code,
        station_name=station.station_name,
        das_id=station.das_id,
        technician_id=record.technician_id,
        technician_name=technician_name,
        activity_type=record.activity_type,
        calibration_diff_pct=(
            float(record.calibration_diff_pct)
            if record.calibration_diff_pct is not None
            else None
        ),
        notes=record.notes,
        performed_at=record.performed_at,
        created_at=record.created_at,
        station_health_status=station.health_status,
    )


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
    "/maintenance",
    response_model=StationMaintenanceListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_all_maintenance(
    station_code: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    activity_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: AuthenticatedUser = Depends(require_permission("maintenance", "R")),
    db: AsyncSession = Depends(get_db),
) -> StationMaintenanceListResponse:
    """Mengambil daftar riwayat perawatan dan kalibrasi titik pantau."""
    filters = []
    if station_code:
        filters.append(StationMaintenance.station_code == station_code)
    if das_id:
        filters.append(Station.das_id == das_id)
    if activity_type:
        filters.append(StationMaintenance.activity_type == activity_type)

    count_stmt = select(func.count(StationMaintenance.maintenance_id)).join(
        Station, StationMaintenance.station_code == Station.station_code
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(StationMaintenance, Station, User.full_name)
        .join(Station, StationMaintenance.station_code == Station.station_code)
        .join(User, StationMaintenance.technician_id == User.user_id)
        .order_by(StationMaintenance.performed_at.desc(), StationMaintenance.maintenance_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    return StationMaintenanceListResponse(
        total=total,
        items=[_to_maintenance_out(rec, st, tech_name) for rec, st, tech_name in rows],
    )


@router.patch(
    "/maintenance/{maintenance_id}",
    response_model=StationMaintenanceOut,
    status_code=status.HTTP_200_OK,
)
async def update_maintenance_record(
    maintenance_id: int,
    payload: StationMaintenanceUpdateRequest,
    _user: AuthenticatedUser = Depends(require_permission("maintenance", "U")),
    db: AsyncSession = Depends(get_db),
) -> StationMaintenanceOut:
    """Memperbarui catatan perawatan/kalibrasi titik pantau."""
    row = (
        await db.execute(
            select(StationMaintenance, Station, User.full_name)
            .join(Station, StationMaintenance.station_code == Station.station_code)
            .join(User, StationMaintenance.technician_id == User.user_id)
            .where(StationMaintenance.maintenance_id == maintenance_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Catatan perawatan dengan ID {maintenance_id} tidak ditemukan.",
        )

    record, station, tech_name = row
    if payload.activity_type is not None:
        record.activity_type = payload.activity_type
    if payload.calibration_diff_pct is not None:
        record.calibration_diff_pct = payload.calibration_diff_pct
    if payload.notes is not None:
        record.notes = payload.notes.strip()
    if payload.performed_at is not None:
        record.performed_at = payload.performed_at
    if payload.set_health_status is not None:
        station.health_status = payload.set_health_status

    await db.commit()
    await db.refresh(record)
    await db.refresh(station)
    return _to_maintenance_out(record, station, tech_name)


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


@router.get(
    "/{station_code}/maintenance",
    response_model=StationMaintenanceListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_station_maintenance(
    station_code: str,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(require_permission("maintenance", "R")),
    db: AsyncSession = Depends(get_db),
) -> StationMaintenanceListResponse:
    """Mengambil riwayat perawatan dan kalibrasi untuk satu titik pantau."""
    station = (
        await db.execute(select(Station).where(Station.station_code == station_code))
    ).scalar_one_or_none()
    if station is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Titik pantau '{station_code}' tidak ditemukan.",
        )

    return await list_all_maintenance(
        station_code=station_code,
        das_id=None,
        activity_type=None,
        limit=limit,
        offset=offset,
        _user=user,
        db=db,
    )


@router.post(
    "/{station_code}/maintenance",
    response_model=StationMaintenanceOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_station_maintenance(
    station_code: str,
    payload: StationMaintenanceCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("maintenance", "C")),
    db: AsyncSession = Depends(get_db),
) -> StationMaintenanceOut:
    """Mencatat aktivitas kalibrasi atau perawatan titik pantau oleh Pengelola Sensor/Admin."""
    station = (
        await db.execute(select(Station).where(Station.station_code == station_code))
    ).scalar_one_or_none()
    if station is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Titik pantau '{station_code}' tidak ditemukan.",
        )

    record = StationMaintenance(
        station_code=station.station_code,
        technician_id=current_user.user_id,
        activity_type=payload.activity_type,
        calibration_diff_pct=payload.calibration_diff_pct,
        notes=payload.notes.strip(),
        performed_at=payload.performed_at,
    )
    db.add(record)

    if payload.set_health_status is not None:
        station.health_status = payload.set_health_status

    await db.commit()
    await db.refresh(record)
    await db.refresh(station)
    return _to_maintenance_out(record, station, current_user.full_name)
