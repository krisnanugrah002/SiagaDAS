from datetime import datetime, timezone
import secrets
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.core.security import hash_token
from app.db.session import get_db
from app.models import Das, DeviceToken, Nagari, Siren, Station
from app.schemas.admin import (
    DasCreateRequest,
    DasListResponse,
    DasOut,
    DasUpdateRequest,
    DeviceTokenIssueRequest,
    DeviceTokenIssueResponse,
    DeviceTokenListResponse,
    DeviceTokenOut,
    NagariCreateRequest,
    NagariListResponse,
    NagariOut,
    NagariUpdateRequest,
    SirenCreateRequest,
    SirenCreateResponse,
    SirenListResponse,
    SirenOut,
    SirenRotateTokenResponse,
    SirenUpdateRequest,
    StationCreateRequest,
    StationListResponse,
    StationOut,
    StationUpdateRequest,
)
from app.services.admin_audit import ensure_das_and_nagari_scope, record_admin_audit

das_router = APIRouter(prefix="/das", tags=["Administrasi Master Wilayah"])
nagaris_router = APIRouter(prefix="/nagaris", tags=["Administrasi Master Wilayah"])
stations_router = APIRouter(prefix="/stations", tags=["Administrasi Titik Pantau"])
sirens_admin_router = APIRouter(prefix="/sirens", tags=["Administrasi Sirene"])
device_tokens_router = APIRouter(prefix="/device-tokens", tags=["Administrasi Token Perangkat"])


def _to_das_out(das: Das) -> DasOut:
    return DasOut(
        das_id=das.das_id,
        das_name=das.das_name,
        url_slug=das.url_slug,
        description=das.description,
        boundary_geojson=das.boundary_geojson,
        is_active=das.is_active,
        created_at=das.created_at,
    )


def _snapshot_das(das: Das) -> dict[str, Any]:
    return {
        "das_id": das.das_id,
        "das_name": das.das_name,
        "url_slug": das.url_slug,
        "description": das.description,
        "is_active": das.is_active,
    }


def _to_nagari_out(nagari: Nagari) -> NagariOut:
    return NagariOut(
        nagari_id=nagari.nagari_id,
        das_id=nagari.das_id,
        nagari_name=nagari.nagari_name,
        slug=nagari.slug,
        district_name=nagari.district_name,
        pilot_cluster=nagari.pilot_cluster,
        center_lat=float(nagari.center_lat) if nagari.center_lat is not None else None,
        center_lng=float(nagari.center_lng) if nagari.center_lng is not None else None,
        is_active=nagari.is_active,
        created_at=nagari.created_at,
    )


def _snapshot_nagari(nagari: Nagari) -> dict[str, Any]:
    return {
        "nagari_id": nagari.nagari_id,
        "das_id": nagari.das_id,
        "nagari_name": nagari.nagari_name,
        "slug": nagari.slug,
        "district_name": nagari.district_name,
        "pilot_cluster": nagari.pilot_cluster,
        "center_lat": nagari.center_lat,
        "center_lng": nagari.center_lng,
        "is_active": nagari.is_active,
    }


def _to_station_out(station: Station) -> StationOut:
    return StationOut(
        station_code=station.station_code,
        das_id=station.das_id,
        nagari_id=station.nagari_id,
        station_name=station.station_name,
        position_zone=station.position_zone,  # type: ignore[arg-type]
        pilot_cluster=station.pilot_cluster,
        latitude=float(station.latitude),
        longitude=float(station.longitude),
        health_status=station.health_status,  # type: ignore[arg-type]
        battery_pct=float(station.battery_pct) if station.battery_pct is not None else None,
        installed_at=station.installed_at,
        is_active=station.is_active,
    )


def _snapshot_station(station: Station) -> dict[str, Any]:
    return {
        "station_code": station.station_code,
        "das_id": station.das_id,
        "nagari_id": station.nagari_id,
        "station_name": station.station_name,
        "position_zone": station.position_zone,
        "pilot_cluster": station.pilot_cluster,
        "latitude": station.latitude,
        "longitude": station.longitude,
        "health_status": station.health_status,
        "battery_pct": station.battery_pct,
        "is_active": station.is_active,
    }


def _to_siren_out(siren: Siren, das_id: str | None) -> SirenOut:
    return SirenOut(
        siren_id=siren.siren_id,
        nagari_id=siren.nagari_id,
        das_id=das_id,
        siren_name=siren.siren_name,
        siren_type=siren.siren_type,  # type: ignore[arg-type]
        latitude=float(siren.latitude),
        longitude=float(siren.longitude),
        online_status=siren.online_status,  # type: ignore[arg-type]
        power_source=siren.power_source,
        has_token=bool(siren.siren_token_hash),
        last_heartbeat_at=siren.last_heartbeat_at,
        is_active=siren.is_active,
    )


def _snapshot_siren(siren: Siren) -> dict[str, Any]:
    return {
        "siren_id": siren.siren_id,
        "nagari_id": siren.nagari_id,
        "siren_name": siren.siren_name,
        "siren_type": siren.siren_type,
        "latitude": siren.latitude,
        "longitude": siren.longitude,
        "online_status": siren.online_status,
        "power_source": siren.power_source,
        "has_token": bool(siren.siren_token_hash),
        "is_active": siren.is_active,
    }


def _mask_hash(token_hash: str) -> str:
    return f"{token_hash[:12]}..." if len(token_hash) > 12 else token_hash


def _to_device_token_out(token: DeviceToken) -> DeviceTokenOut:
    return DeviceTokenOut(
        token_id=token.token_id,
        station_code=token.station_code,
        token_hash_preview=_mask_hash(token.token_hash),
        token_label=token.token_label,
        is_active=token.is_active,
        issued_at=token.issued_at,
        revoked_at=token.revoked_at,
        created_by=token.created_by,
    )


def _snapshot_device_token(token: DeviceToken) -> dict[str, Any]:
    return {
        "token_id": token.token_id,
        "station_code": token.station_code,
        "token_label": token.token_label,
        "token_hash_preview": _mask_hash(token.token_hash),
        "is_active": token.is_active,
        "revoked_at": token.revoked_at,
    }


async def _get_das_or_404(db: AsyncSession, das_id: str) -> Das:
    das = await db.get(Das, das_id)
    if das is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"DAS '{das_id}' tidak ditemukan.",
        )
    return das


async def _get_nagari_or_404(db: AsyncSession, nagari_id: str) -> Nagari:
    nagari = await db.get(Nagari, nagari_id)
    if nagari is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Nagari '{nagari_id}' tidak ditemukan.",
        )
    return nagari


async def _get_station_or_404(db: AsyncSession, station_code: str) -> Station:
    station = await db.get(Station, station_code)
    if station is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Titik pantau '{station_code}' tidak ditemukan.",
        )
    return station


async def _get_siren_with_das_or_404(db: AsyncSession, siren_id: str) -> tuple[Siren, str | None]:
    row = (
        await db.execute(
            select(Siren, Nagari.das_id)
            .outerjoin(Nagari, Siren.nagari_id == Nagari.nagari_id)
            .where(Siren.siren_id == siren_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Unit sirene '{siren_id}' tidak ditemukan.",
        )
    return row[0], row[1]


# ---------------------------------------------------------------------------
# DAS Endpoints (/das)
# ---------------------------------------------------------------------------


@das_router.get("", response_model=DasListResponse, status_code=status.HTTP_200_OK)
async def list_das(
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> DasListResponse:
    """Mengambil daftar Daerah Aliran Sungai (DAS)."""
    stmt = select(Das)
    if is_active is not None:
        stmt = stmt.where(Das.is_active.is_(is_active))
    rows = (await db.execute(stmt.order_by(Das.das_id.asc()))).scalars().all()
    items = [_to_das_out(row) for row in rows]
    return DasListResponse(total=len(items), items=items)


@das_router.get("/{das_id}", response_model=DasOut, status_code=status.HTTP_200_OK)
async def get_das_detail(
    das_id: str,
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> DasOut:
    """Mengambil detail satu DAS."""
    return _to_das_out(await _get_das_or_404(db, das_id))


@das_router.post("", response_model=DasOut, status_code=status.HTTP_201_CREATED)
async def create_das(
    payload: DasCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> DasOut:
    """Menambahkan data master DAS baru."""
    duplicate = (
        await db.execute(
            select(Das.das_id).where(
                or_(
                    Das.das_id == payload.das_id,
                    Das.das_name == payload.das_name,
                    Das.url_slug == payload.url_slug,
                )
            )
        )
    ).first()
    if duplicate is not None:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="CONFLICT",
            message=f"DAS dengan ID/nama/slug tersebut sudah terdaftar.",
        )

    das = Das(
        das_id=payload.das_id,
        das_name=payload.das_name,
        url_slug=payload.url_slug,
        description=payload.description,
        boundary_geojson=payload.boundary_geojson,
        is_active=payload.is_active,
    )
    db.add(das)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="DAS_CREATED",
        entity_name="t_das",
        entity_id=das.das_id,
        old_value=None,
        new_value=_snapshot_das(das),
        request=request,
    )
    await db.commit()
    await db.refresh(das)
    return _to_das_out(das)


@das_router.patch("/{das_id}", response_model=DasOut, status_code=status.HTTP_200_OK)
async def update_das(
    das_id: str,
    payload: DasUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> DasOut:
    """Memperbarui metadata wilayah DAS."""
    das = await _get_das_or_404(db, das_id)
    old_value = _snapshot_das(das)

    if payload.das_name is not None and payload.das_name != das.das_name:
        dup = (
            await db.execute(select(Das.das_id).where(Das.das_name == payload.das_name, Das.das_id != das_id))
        ).first()
        if dup:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFLICT",
                message=f"Nama DAS '{payload.das_name}' sudah digunakan.",
            )
        das.das_name = payload.das_name

    if payload.url_slug is not None and payload.url_slug != das.url_slug:
        dup = (
            await db.execute(select(Das.das_id).where(Das.url_slug == payload.url_slug, Das.das_id != das_id))
        ).first()
        if dup:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFLICT",
                message=f"URL slug '{payload.url_slug}' sudah digunakan.",
            )
        das.url_slug = payload.url_slug

    if "description" in payload.model_fields_set:
        das.description = payload.description.strip() if payload.description else None
    if "boundary_geojson" in payload.model_fields_set:
        das.boundary_geojson = payload.boundary_geojson
    if payload.is_active is not None:
        das.is_active = payload.is_active

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="DAS_UPDATED",
        entity_name="t_das",
        entity_id=das.das_id,
        old_value=old_value,
        new_value=_snapshot_das(das),
        request=request,
    )
    await db.commit()
    await db.refresh(das)
    return _to_das_out(das)


@das_router.delete("/{das_id}", response_model=DasOut, status_code=status.HTTP_200_OK)
async def deactivate_das(
    das_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> DasOut:
    """Menonaktifkan data DAS (soft-deactivate)."""
    das = await _get_das_or_404(db, das_id)
    old_value = _snapshot_das(das)
    das.is_active = False

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="DAS_DEACTIVATED",
        entity_name="t_das",
        entity_id=das.das_id,
        old_value=old_value,
        new_value=_snapshot_das(das),
        request=request,
    )
    await db.commit()
    await db.refresh(das)
    return _to_das_out(das)


# ---------------------------------------------------------------------------
# Nagari Endpoints (/nagaris)
# ---------------------------------------------------------------------------


@nagaris_router.get("", response_model=NagariListResponse, status_code=status.HTTP_200_OK)
async def list_nagaris(
    das_id: str | None = Query(default=None),
    pilot_cluster: int | None = Query(default=None, ge=1, le=3),
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> NagariListResponse:
    """Mengambil daftar Nagari dengan filter opsional DAS, kluster, dan status."""
    stmt = select(Nagari)
    if das_id:
        stmt = stmt.where(Nagari.das_id == das_id.strip())
    if pilot_cluster is not None:
        stmt = stmt.where(Nagari.pilot_cluster == pilot_cluster)
    if is_active is not None:
        stmt = stmt.where(Nagari.is_active.is_(is_active))
    rows = (await db.execute(stmt.order_by(Nagari.nagari_id.asc()))).scalars().all()
    items = [_to_nagari_out(row) for row in rows]
    return NagariListResponse(total=len(items), items=items)


@nagaris_router.get("/{nagari_id}", response_model=NagariOut, status_code=status.HTTP_200_OK)
async def get_nagari_detail(
    nagari_id: str,
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> NagariOut:
    """Mengambil detail satu Nagari."""
    return _to_nagari_out(await _get_nagari_or_404(db, nagari_id))


@nagaris_router.post("", response_model=NagariOut, status_code=status.HTTP_201_CREATED)
async def create_nagari(
    payload: NagariCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> NagariOut:
    """Menambahkan data master Nagari baru."""
    await _get_das_or_404(db, payload.das_id)
    dup = (
        await db.execute(
            select(Nagari.nagari_id).where(
                or_(Nagari.nagari_id == payload.nagari_id, Nagari.slug == payload.slug)
            )
        )
    ).first()
    if dup is not None:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="CONFLICT",
            message="Nagari dengan ID atau slug tersebut sudah terdaftar.",
        )

    nagari = Nagari(
        nagari_id=payload.nagari_id,
        das_id=payload.das_id,
        nagari_name=payload.nagari_name,
        slug=payload.slug,
        district_name=payload.district_name,
        pilot_cluster=payload.pilot_cluster,
        center_lat=payload.center_lat,
        center_lng=payload.center_lng,
        is_active=payload.is_active,
    )
    db.add(nagari)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="NAGARI_CREATED",
        entity_name="t_nagari",
        entity_id=nagari.nagari_id,
        old_value=None,
        new_value=_snapshot_nagari(nagari),
        request=request,
    )
    await db.commit()
    await db.refresh(nagari)
    return _to_nagari_out(nagari)


@nagaris_router.patch("/{nagari_id}", response_model=NagariOut, status_code=status.HTTP_200_OK)
async def update_nagari(
    nagari_id: str,
    payload: NagariUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> NagariOut:
    """Memperbarui metadata wilayah Nagari."""
    nagari = await _get_nagari_or_404(db, nagari_id)
    old_value = _snapshot_nagari(nagari)

    if payload.das_id is not None and payload.das_id != nagari.das_id:
        await _get_das_or_404(db, payload.das_id)
        nagari.das_id = payload.das_id
    if payload.slug is not None and payload.slug != nagari.slug:
        dup = (
            await db.execute(select(Nagari.nagari_id).where(Nagari.slug == payload.slug, Nagari.nagari_id != nagari_id))
        ).first()
        if dup:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="CONFLICT",
                message=f"Slug Nagari '{payload.slug}' sudah digunakan.",
            )
        nagari.slug = payload.slug
    if payload.nagari_name is not None:
        nagari.nagari_name = payload.nagari_name
    if payload.district_name is not None:
        nagari.district_name = payload.district_name
    if payload.pilot_cluster is not None:
        nagari.pilot_cluster = payload.pilot_cluster
    if "center_lat" in payload.model_fields_set:
        nagari.center_lat = payload.center_lat
    if "center_lng" in payload.model_fields_set:
        nagari.center_lng = payload.center_lng
    if payload.is_active is not None:
        nagari.is_active = payload.is_active

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="NAGARI_UPDATED",
        entity_name="t_nagari",
        entity_id=nagari.nagari_id,
        old_value=old_value,
        new_value=_snapshot_nagari(nagari),
        request=request,
    )
    await db.commit()
    await db.refresh(nagari)
    return _to_nagari_out(nagari)


@nagaris_router.delete("/{nagari_id}", response_model=NagariOut, status_code=status.HTTP_200_OK)
async def deactivate_nagari(
    nagari_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> NagariOut:
    """Menonaktifkan data Nagari (soft-deactivate)."""
    nagari = await _get_nagari_or_404(db, nagari_id)
    old_value = _snapshot_nagari(nagari)
    nagari.is_active = False

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="NAGARI_DEACTIVATED",
        entity_name="t_nagari",
        entity_id=nagari.nagari_id,
        old_value=old_value,
        new_value=_snapshot_nagari(nagari),
        request=request,
    )
    await db.commit()
    await db.refresh(nagari)
    return _to_nagari_out(nagari)


# ---------------------------------------------------------------------------
# Station Endpoints (/stations)
# ---------------------------------------------------------------------------


@stations_router.get("", response_model=StationListResponse, status_code=status.HTTP_200_OK)
async def list_stations(
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    position_zone: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> StationListResponse:
    """Mengambil daftar titik pantau (stasiun sensor)."""
    stmt = select(Station)
    if das_id:
        stmt = stmt.where(Station.das_id == das_id.strip())
    if nagari_id:
        stmt = stmt.where(Station.nagari_id == nagari_id.strip())
    if position_zone:
        stmt = stmt.where(Station.position_zone == position_zone.strip())
    if is_active is not None:
        stmt = stmt.where(Station.is_active.is_(is_active))
    rows = (await db.execute(stmt.order_by(Station.station_code.asc()))).scalars().all()
    items = [_to_station_out(row) for row in rows]
    return StationListResponse(total=len(items), items=items)


@stations_router.get("/{station_code}", response_model=StationOut, status_code=status.HTTP_200_OK)
async def get_station_detail(
    station_code: str,
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> StationOut:
    """Mengambil detail satu titik pantau."""
    return _to_station_out(await _get_station_or_404(db, station_code))


@stations_router.post("", response_model=StationOut, status_code=status.HTTP_201_CREATED)
async def create_station(
    payload: StationCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> StationOut:
    """Mendaftarkan titik pantau telemetri baru."""
    await ensure_das_and_nagari_scope(db, das_id=payload.das_id, nagari_id=payload.nagari_id)
    if await db.get(Station, payload.station_code) is not None:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="CONFLICT",
            message=f"Titik pantau '{payload.station_code}' sudah terdaftar.",
        )

    station = Station(
        station_code=payload.station_code,
        das_id=payload.das_id,
        nagari_id=payload.nagari_id,
        station_name=payload.station_name,
        position_zone=payload.position_zone,
        pilot_cluster=payload.pilot_cluster,
        latitude=payload.latitude,
        longitude=payload.longitude,
        health_status=payload.health_status,
        battery_pct=payload.battery_pct,
        installed_at=payload.installed_at,
        is_active=payload.is_active,
    )
    db.add(station)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="STATION_CREATED",
        entity_name="t_station",
        entity_id=station.station_code,
        old_value=None,
        new_value=_snapshot_station(station),
        request=request,
    )
    await db.commit()
    await db.refresh(station)
    return _to_station_out(station)


@stations_router.patch("/{station_code}", response_model=StationOut, status_code=status.HTTP_200_OK)
async def update_station(
    station_code: str,
    payload: StationUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> StationOut:
    """Memperbarui metadata titik pantau telemetri."""
    station = await _get_station_or_404(db, station_code)
    old_value = _snapshot_station(station)

    next_das = payload.das_id if payload.das_id is not None else station.das_id
    next_nagari = payload.nagari_id if payload.nagari_id is not None else station.nagari_id
    await ensure_das_and_nagari_scope(db, das_id=next_das, nagari_id=next_nagari)

    station.das_id = next_das
    station.nagari_id = next_nagari
    if payload.station_name is not None:
        station.station_name = payload.station_name
    if payload.position_zone is not None:
        station.position_zone = payload.position_zone
    if payload.pilot_cluster is not None:
        station.pilot_cluster = payload.pilot_cluster
    if payload.latitude is not None:
        station.latitude = payload.latitude
    if payload.longitude is not None:
        station.longitude = payload.longitude
    if payload.health_status is not None:
        station.health_status = payload.health_status
    if "battery_pct" in payload.model_fields_set:
        station.battery_pct = payload.battery_pct
    if "installed_at" in payload.model_fields_set:
        station.installed_at = payload.installed_at
    if payload.is_active is not None:
        station.is_active = payload.is_active

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="STATION_UPDATED",
        entity_name="t_station",
        entity_id=station.station_code,
        old_value=old_value,
        new_value=_snapshot_station(station),
        request=request,
    )
    await db.commit()
    await db.refresh(station)
    return _to_station_out(station)


@stations_router.delete("/{station_code}", response_model=StationOut, status_code=status.HTTP_200_OK)
async def deactivate_station(
    station_code: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> StationOut:
    """Menonaktifkan titik pantau sekaligus mencabut token perangkat aktif milik titik tersebut."""
    station = await _get_station_or_404(db, station_code)
    old_value = _snapshot_station(station)
    now = datetime.now(timezone.utc)
    station.is_active = False

    active_tokens = (
        await db.execute(
            select(DeviceToken).where(
                DeviceToken.station_code == station.station_code,
                DeviceToken.is_active.is_(True),
            )
        )
    ).scalars().all()
    for token in active_tokens:
        token_old = _snapshot_device_token(token)
        token.is_active = False
        token.revoked_at = now
        record_admin_audit(
            db,
            current_user=current_user,
            action_type="DEVICE_TOKEN_REVOKED",
            entity_name="t_device_token",
            entity_id=str(token.token_id),
            old_value=token_old,
            new_value=_snapshot_device_token(token),
            request=request,
        )

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="STATION_DEACTIVATED",
        entity_name="t_station",
        entity_id=station.station_code,
        old_value=old_value,
        new_value=_snapshot_station(station),
        request=request,
    )
    await db.commit()
    await db.refresh(station)
    return _to_station_out(station)


# ---------------------------------------------------------------------------
# Siren Master Endpoints (/sirens) — tidak menimpa /sirens/{id}/heartbeat & /ack
# ---------------------------------------------------------------------------


@sirens_admin_router.get("", response_model=SirenListResponse, status_code=status.HTTP_200_OK)
async def list_sirens(
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> SirenListResponse:
    """Mengambil daftar master unit sirene beserta relasi Nagari/DAS."""
    stmt = select(Siren, Nagari.das_id).join(Nagari, Siren.nagari_id == Nagari.nagari_id)
    if das_id:
        stmt = stmt.where(Nagari.das_id == das_id.strip())
    if nagari_id:
        stmt = stmt.where(Siren.nagari_id == nagari_id.strip())
    if is_active is not None:
        stmt = stmt.where(Siren.is_active.is_(is_active))
    rows = (await db.execute(stmt.order_by(Siren.siren_id.asc()))).all()
    items = [_to_siren_out(siren, row_das_id) for siren, row_das_id in rows]
    return SirenListResponse(total=len(items), items=items)


@sirens_admin_router.get("/{siren_id}", response_model=SirenOut, status_code=status.HTTP_200_OK)
async def get_siren_detail(
    siren_id: str,
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> SirenOut:
    """Mengambil detail master satu unit sirene."""
    siren, das_id = await _get_siren_with_das_or_404(db, siren_id)
    return _to_siren_out(siren, das_id)


@sirens_admin_router.post("", response_model=SirenCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_siren(
    payload: SirenCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> SirenCreateResponse:
    """Mendaftarkan unit sirene baru (dan opsional menerbitkan raw_token sekali lihat)."""
    nagari = await _get_nagari_or_404(db, payload.nagari_id)
    if await db.get(Siren, payload.siren_id) is not None:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="CONFLICT",
            message=f"Unit sirene '{payload.siren_id}' sudah terdaftar.",
        )

    raw_token: str | None = None
    token_hash: str | None = None
    if payload.issue_token:
        raw_token = f"srn_{secrets.token_urlsafe(32)}"
        token_hash = hash_token(raw_token)

    siren = Siren(
        siren_id=payload.siren_id,
        nagari_id=payload.nagari_id,
        siren_name=payload.siren_name,
        siren_type=payload.siren_type,
        latitude=payload.latitude,
        longitude=payload.longitude,
        online_status=payload.online_status,
        power_source=payload.power_source,
        siren_token_hash=token_hash,
        is_active=payload.is_active,
    )
    db.add(siren)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="SIREN_CREATED",
        entity_name="t_siren",
        entity_id=siren.siren_id,
        old_value=None,
        new_value=_snapshot_siren(siren),
        request=request,
    )
    await db.commit()
    await db.refresh(siren)
    out = _to_siren_out(siren, nagari.das_id)
    return SirenCreateResponse(**out.model_dump(), raw_token=raw_token)


@sirens_admin_router.patch("/{siren_id}", response_model=SirenOut, status_code=status.HTTP_200_OK)
async def update_siren(
    siren_id: str,
    payload: SirenUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> SirenOut:
    """Memperbarui metadata master unit sirene."""
    siren, das_id = await _get_siren_with_das_or_404(db, siren_id)
    old_value = _snapshot_siren(siren)

    if payload.nagari_id is not None and payload.nagari_id != siren.nagari_id:
        nagari = await _get_nagari_or_404(db, payload.nagari_id)
        siren.nagari_id = nagari.nagari_id
        das_id = nagari.das_id
    if payload.siren_name is not None:
        siren.siren_name = payload.siren_name
    if payload.siren_type is not None:
        siren.siren_type = payload.siren_type
    if payload.latitude is not None:
        siren.latitude = payload.latitude
    if payload.longitude is not None:
        siren.longitude = payload.longitude
    if payload.online_status is not None:
        siren.online_status = payload.online_status
    if "power_source" in payload.model_fields_set:
        siren.power_source = payload.power_source
    if payload.is_active is not None:
        siren.is_active = payload.is_active

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="SIREN_UPDATED",
        entity_name="t_siren",
        entity_id=siren.siren_id,
        old_value=old_value,
        new_value=_snapshot_siren(siren),
        request=request,
    )
    await db.commit()
    await db.refresh(siren)
    return _to_siren_out(siren, das_id)


@sirens_admin_router.delete("/{siren_id}", response_model=SirenOut, status_code=status.HTTP_200_OK)
async def deactivate_siren(
    siren_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> SirenOut:
    """Menonaktifkan unit sirene (soft-deactivate)."""
    siren, das_id = await _get_siren_with_das_or_404(db, siren_id)
    old_value = _snapshot_siren(siren)
    siren.is_active = False

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="SIREN_DEACTIVATED",
        entity_name="t_siren",
        entity_id=siren.siren_id,
        old_value=old_value,
        new_value=_snapshot_siren(siren),
        request=request,
    )
    await db.commit()
    await db.refresh(siren)
    return _to_siren_out(siren, das_id)


@sirens_admin_router.post(
    "/{siren_id}/rotate-token",
    response_model=SirenRotateTokenResponse,
    status_code=status.HTTP_200_OK,
)
async def rotate_siren_token(
    siren_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> SirenRotateTokenResponse:
    """Merotasi token autentikasi unit sirene dan mengembalikan raw_token sekali lihat."""
    siren, _das_id = await _get_siren_with_das_or_404(db, siren_id)
    old_value = _snapshot_siren(siren)

    raw_token = f"srn_{secrets.token_urlsafe(32)}"
    siren.siren_token_hash = hash_token(raw_token)

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="SIREN_TOKEN_ROTATED",
        entity_name="t_siren",
        entity_id=siren.siren_id,
        old_value=old_value,
        new_value=_snapshot_siren(siren),
        request=request,
    )
    await db.commit()
    return SirenRotateTokenResponse(
        siren_id=siren.siren_id,
        raw_token=raw_token,
        message="Token sirene berhasil dirotasi. Simpan token sekarang karena tidak dapat dilihat kembali.",
    )


# ---------------------------------------------------------------------------
# Device Token Endpoints (/device-tokens)
# ---------------------------------------------------------------------------


@device_tokens_router.get("", response_model=DeviceTokenListResponse, status_code=status.HTTP_200_OK)
async def list_device_tokens(
    station_code: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("master_data", "R")),
    db: AsyncSession = Depends(get_db),
) -> DeviceTokenListResponse:
    """Mengambil daftar token perangkat (hanya menampilkan preview hash, bukan token mentah)."""
    stmt = select(DeviceToken)
    if station_code:
        stmt = stmt.where(DeviceToken.station_code == station_code.strip())
    if is_active is not None:
        stmt = stmt.where(DeviceToken.is_active.is_(is_active))
    rows = (
        await db.execute(stmt.order_by(DeviceToken.issued_at.desc(), DeviceToken.token_id.desc()))
    ).scalars().all()
    items = [_to_device_token_out(row) for row in rows]
    return DeviceTokenListResponse(total=len(items), items=items)


@device_tokens_router.post("", response_model=DeviceTokenIssueResponse, status_code=status.HTTP_201_CREATED)
async def issue_device_token(
    payload: DeviceTokenIssueRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> DeviceTokenIssueResponse:
    """Menerbitkan token perangkat baru untuk titik pantau dan mengembalikan raw_token sekali."""
    station = await _get_station_or_404(db, payload.station_code)
    if not station.is_active:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="STATION_INACTIVE",
            message=f"Titik pantau '{station.station_code}' tidak aktif sehingga token baru tidak dapat diterbitkan.",
        )

    now = datetime.now(timezone.utc)
    if payload.revoke_existing:
        existing_tokens = (
            await db.execute(
                select(DeviceToken).where(
                    DeviceToken.station_code == station.station_code,
                    DeviceToken.is_active.is_(True),
                )
            )
        ).scalars().all()
        for existing in existing_tokens:
            old_existing = _snapshot_device_token(existing)
            existing.is_active = False
            existing.revoked_at = now
            record_admin_audit(
                db,
                current_user=current_user,
                action_type="DEVICE_TOKEN_REVOKED",
                entity_name="t_device_token",
                entity_id=str(existing.token_id),
                old_value=old_existing,
                new_value=_snapshot_device_token(existing),
                request=request,
            )

    raw_token = f"sgd_{secrets.token_urlsafe(32)}"
    token = DeviceToken(
        station_code=station.station_code,
        token_hash=hash_token(raw_token),
        token_label=payload.token_label,
        is_active=True,
        created_by=current_user.user_id,
    )
    db.add(token)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="DEVICE_TOKEN_ISSUED",
        entity_name="t_device_token",
        entity_id=str(token.token_id),
        old_value=None,
        new_value=_snapshot_device_token(token),
        request=request,
    )
    await db.commit()
    await db.refresh(token)
    out = _to_device_token_out(token)
    return DeviceTokenIssueResponse(**out.model_dump(), raw_token=raw_token)


@device_tokens_router.post(
    "/{token_id}/revoke",
    response_model=DeviceTokenOut,
    status_code=status.HTTP_200_OK,
)
async def revoke_device_token(
    token_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> DeviceTokenOut:
    """Mencabut token perangkat sehingga tidak lagi diterima endpoint telemetri."""
    token = await db.get(DeviceToken, token_id)
    if token is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Token perangkat dengan ID {token_id} tidak ditemukan.",
        )
    if not token.is_active:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="TOKEN_ALREADY_REVOKED",
            message=f"Token perangkat ID {token_id} sudah berstatus dicabut.",
        )

    old_value = _snapshot_device_token(token)
    token.is_active = False
    token.revoked_at = datetime.now(timezone.utc)

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="DEVICE_TOKEN_REVOKED",
        entity_name="t_device_token",
        entity_id=str(token.token_id),
        old_value=old_value,
        new_value=_snapshot_device_token(token),
        request=request,
    )
    await db.commit()
    await db.refresh(token)
    return _to_device_token_out(token)
