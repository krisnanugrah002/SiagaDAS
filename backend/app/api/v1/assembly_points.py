from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import AssemblyPoint, EvacuationRoute, Nagari
from app.schemas.evacuation import (
    AssemblyPointCreateRequest,
    AssemblyPointListResponse,
    AssemblyPointOut,
    AssemblyPointUpdateRequest,
    build_gmaps_dir_url,
    build_gmaps_search_url,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/assembly-points", tags=["Titik Kumpul Evakuasi"])


def _to_assembly_point_out(
    point: AssemblyPoint,
    nagari: Nagari | None = None,
) -> AssemblyPointOut:
    lat = float(point.latitude)
    lng = float(point.longitude)
    return AssemblyPointOut(
        assembly_point_id=point.assembly_point_id,
        nagari_id=point.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        point_name=point.point_name,
        address_desc=point.address_desc,
        latitude=lat,
        longitude=lng,
        capacity=point.capacity,
        gmaps_search_url=build_gmaps_search_url(lat, lng),
        gmaps_dir_url=build_gmaps_dir_url(lat, lng),
        is_active=point.is_active,
        updated_at=point.updated_at,
    )


async def _get_assembly_point_or_404(
    db: AsyncSession, assembly_point_id: int
) -> tuple[AssemblyPoint, Nagari]:
    row = (
        await db.execute(
            select(AssemblyPoint, Nagari)
            .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
            .where(AssemblyPoint.assembly_point_id == assembly_point_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Titik kumpul #{assembly_point_id} tidak ditemukan.",
            details={"assembly_point_id": assembly_point_id},
        )
    return row[0], row[1]


@router.get("", response_model=AssemblyPointListResponse, status_code=status.HTTP_200_OK)
async def list_assembly_points(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "R")),
    db: AsyncSession = Depends(get_db),
) -> AssemblyPointListResponse:
    """Mengambil daftar titik kumpul evakuasi (t_assembly_point)."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(AssemblyPoint.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if is_active is not None:
        filters.append(AssemblyPoint.is_active.is_(is_active))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                AssemblyPoint.point_name.ilike(pattern),
                AssemblyPoint.address_desc.ilike(pattern),
            )
        )

    count_stmt = (
        select(func.count(AssemblyPoint.assembly_point_id))
        .select_from(AssemblyPoint)
        .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(AssemblyPoint, Nagari)
        .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
        .order_by(AssemblyPoint.assembly_point_id.asc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    return AssemblyPointListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_assembly_point_out(p, n) for p, n in rows],
    )


@router.post("", response_model=AssemblyPointOut, status_code=status.HTTP_201_CREATED)
async def create_assembly_point(
    payload: AssemblyPointCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "C")),
    db: AsyncSession = Depends(get_db),
) -> AssemblyPointOut:
    """Menambahkan titik kumpul evakuasi baru."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)

    point = AssemblyPoint(
        nagari_id=target_nagari_id,
        point_name=payload.point_name.strip(),
        address_desc=payload.address_desc,
        latitude=payload.latitude,
        longitude=payload.longitude,
        capacity=payload.capacity,
        is_active=True,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(point)
    await db.commit()
    await db.refresh(point)
    return _to_assembly_point_out(point, nagari)


@router.patch(
    "/{assembly_point_id}",
    response_model=AssemblyPointOut,
    status_code=status.HTTP_200_OK,
)
async def update_assembly_point(
    assembly_point_id: int,
    payload: AssemblyPointUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "U")),
    db: AsyncSession = Depends(get_db),
) -> AssemblyPointOut:
    """Memperbarui titik kumpul evakuasi."""
    point, nagari = await _get_assembly_point_or_404(db, assembly_point_id)
    enforce_inventory_nagari_scope(current_user, point.nagari_id)

    fields_set = payload.model_fields_set
    if payload.nagari_id is not None:
        target_nagari_id = payload.nagari_id.strip()
        if target_nagari_id != point.nagari_id:
            enforce_inventory_nagari_scope(current_user, target_nagari_id)
            nagari = await get_active_nagari_or_404(db, target_nagari_id)
            point.nagari_id = target_nagari_id
    if payload.point_name is not None:
        point.point_name = payload.point_name.strip()
    if "address_desc" in fields_set:
        point.address_desc = payload.address_desc
    if payload.latitude is not None:
        point.latitude = payload.latitude  # type: ignore[assignment]
    if payload.longitude is not None:
        point.longitude = payload.longitude  # type: ignore[assignment]
    if "capacity" in fields_set:
        point.capacity = payload.capacity
    if payload.is_active is not None:
        point.is_active = payload.is_active

    point.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(point)
    return _to_assembly_point_out(point, nagari)


@router.delete(
    "/{assembly_point_id}",
    response_model=AssemblyPointOut,
    status_code=status.HTTP_200_OK,
)
async def soft_delete_assembly_point(
    assembly_point_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "D")),
    db: AsyncSession = Depends(get_db),
) -> AssemblyPointOut:
    """Menonaktifkan titik kumpul (ditolak 409 jika masih direferensikan jalur evakuasi aktif)."""
    point, nagari = await _get_assembly_point_or_404(db, assembly_point_id)
    enforce_inventory_nagari_scope(current_user, point.nagari_id)

    active_routes_count = (
        await db.execute(
            select(func.count(EvacuationRoute.route_id)).where(
                EvacuationRoute.assembly_point_id == assembly_point_id,
                EvacuationRoute.is_active.is_(True),
            )
        )
    ).scalar_one()
    if active_routes_count > 0:
        raise SiagaDASException(
            status_code=409,
            code="CONFLICT",
            message=(
                f"Titik kumpul #{assembly_point_id} masih digunakan oleh "
                f"{active_routes_count} jalur evakuasi aktif."
            ),
            details={
                "assembly_point_id": assembly_point_id,
                "active_routes_count": active_routes_count,
            },
        )

    point.is_active = False
    point.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(point)
    return _to_assembly_point_out(point, nagari)
