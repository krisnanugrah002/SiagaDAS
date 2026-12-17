from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import AssemblyPoint, EvacuationRoute, Nagari
from app.schemas.evacuation import (
    EvacuationRouteCreateRequest,
    EvacuationRouteListResponse,
    EvacuationRouteOut,
    EvacuationRouteUpdateRequest,
    RouteConditionStatus,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/evacuation-routes", tags=["Jalur Evakuasi"])


def _to_route_out(
    route: EvacuationRoute,
    nagari: Nagari | None = None,
    assembly_point: AssemblyPoint | None = None,
) -> EvacuationRouteOut:
    return EvacuationRouteOut(
        route_id=route.route_id,
        nagari_id=route.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        assembly_point_id=route.assembly_point_id,
        assembly_point_name=assembly_point.point_name if assembly_point else None,
        route_name=route.route_name,
        geojson_geom=route.geojson_geom,
        length_meters=float(route.length_meters) if route.length_meters is not None else None,
        estimated_minutes=route.estimated_minutes,
        condition_status=route.condition_status,  # type: ignore[arg-type]
        version_no=route.version_no,
        is_active=route.is_active,
        updated_by=route.updated_by,
        updated_at=route.updated_at,
    )


async def _get_valid_assembly_point_for_nagari(
    db: AsyncSession,
    assembly_point_id: int,
    nagari_id: str,
) -> AssemblyPoint:
    point = (
        await db.execute(
            select(AssemblyPoint).where(
                AssemblyPoint.assembly_point_id == assembly_point_id,
                AssemblyPoint.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if point is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Titik kumpul #{assembly_point_id} tidak ditemukan atau tidak aktif.",
            details={"assembly_point_id": assembly_point_id},
        )
    if point.nagari_id != nagari_id:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Titik kumpul tujuan harus berada di nagari yang sama dengan jalur evakuasi.",
            details={
                "assembly_point_nagari_id": point.nagari_id,
                "target_nagari_id": nagari_id,
            },
        )
    return point


async def _get_route_bundle_or_404(
    db: AsyncSession, route_id: int
) -> tuple[EvacuationRoute, Nagari, AssemblyPoint]:
    row = (
        await db.execute(
            select(EvacuationRoute, Nagari, AssemblyPoint)
            .join(Nagari, EvacuationRoute.nagari_id == Nagari.nagari_id)
            .join(
                AssemblyPoint,
                EvacuationRoute.assembly_point_id == AssemblyPoint.assembly_point_id,
            )
            .where(EvacuationRoute.route_id == route_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Jalur evakuasi #{route_id} tidak ditemukan.",
            details={"route_id": route_id},
        )
    return row[0], row[1], row[2]


@router.get("", response_model=EvacuationRouteListResponse, status_code=status.HTTP_200_OK)
async def list_evacuation_routes(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    assembly_point_id: int | None = Query(default=None),
    condition_status: RouteConditionStatus | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "R")),
    db: AsyncSession = Depends(get_db),
) -> EvacuationRouteListResponse:
    """Mengambil daftar jalur evakuasi GeoJSON (t_evacuation_route)."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(EvacuationRoute.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if assembly_point_id is not None:
        filters.append(EvacuationRoute.assembly_point_id == assembly_point_id)
    if condition_status is not None:
        filters.append(EvacuationRoute.condition_status == condition_status)
    if is_active is not None:
        filters.append(EvacuationRoute.is_active.is_(is_active))
    if search and search.strip():
        filters.append(EvacuationRoute.route_name.ilike(f"%{search.strip()}%"))

    count_stmt = (
        select(func.count(EvacuationRoute.route_id))
        .select_from(EvacuationRoute)
        .join(Nagari, EvacuationRoute.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(EvacuationRoute, Nagari, AssemblyPoint)
        .join(Nagari, EvacuationRoute.nagari_id == Nagari.nagari_id)
        .join(
            AssemblyPoint,
            EvacuationRoute.assembly_point_id == AssemblyPoint.assembly_point_id,
        )
        .order_by(EvacuationRoute.route_id.asc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    return EvacuationRouteListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_route_out(r, n, ap) for r, n, ap in rows],
    )


@router.post("", response_model=EvacuationRouteOut, status_code=status.HTTP_201_CREATED)
async def create_evacuation_route(
    payload: EvacuationRouteCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "C")),
    db: AsyncSession = Depends(get_db),
) -> EvacuationRouteOut:
    """Menambahkan jalur evakuasi GeoJSON baru menuju titik kumpul."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)
    point = await _get_valid_assembly_point_for_nagari(
        db, payload.assembly_point_id, target_nagari_id
    )

    route = EvacuationRoute(
        nagari_id=target_nagari_id,
        assembly_point_id=payload.assembly_point_id,
        route_name=payload.route_name.strip(),
        geojson_geom=payload.geojson_geom,
        length_meters=payload.length_meters,
        estimated_minutes=payload.estimated_minutes,
        condition_status=payload.condition_status,
        version_no=1,
        is_active=True,
        updated_by=current_user.user_id,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(route)
    await db.commit()
    await db.refresh(route)
    return _to_route_out(route, nagari, point)


@router.patch("/{route_id}", response_model=EvacuationRouteOut, status_code=status.HTTP_200_OK)
async def update_evacuation_route(
    route_id: int,
    payload: EvacuationRouteUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "U")),
    db: AsyncSession = Depends(get_db),
) -> EvacuationRouteOut:
    """Memperbarui jalur evakuasi dan menaikkan version_no (+1)."""
    route, nagari, point = await _get_route_bundle_or_404(db, route_id)
    enforce_inventory_nagari_scope(current_user, route.nagari_id)

    fields_set = payload.model_fields_set
    target_nagari_id = (
        payload.nagari_id.strip() if payload.nagari_id is not None else route.nagari_id
    )
    if target_nagari_id != route.nagari_id:
        enforce_inventory_nagari_scope(current_user, target_nagari_id)
        nagari = await get_active_nagari_or_404(db, target_nagari_id)

    target_ap_id = (
        payload.assembly_point_id
        if payload.assembly_point_id is not None
        else route.assembly_point_id
    )
    if target_ap_id != route.assembly_point_id or target_nagari_id != route.nagari_id:
        point = await _get_valid_assembly_point_for_nagari(db, target_ap_id, target_nagari_id)

    route.nagari_id = target_nagari_id
    route.assembly_point_id = target_ap_id
    if payload.route_name is not None:
        route.route_name = payload.route_name.strip()
    if payload.geojson_geom is not None:
        route.geojson_geom = payload.geojson_geom
    if "length_meters" in fields_set:
        route.length_meters = payload.length_meters  # type: ignore[assignment]
    if "estimated_minutes" in fields_set:
        route.estimated_minutes = payload.estimated_minutes
    if payload.condition_status is not None:
        route.condition_status = payload.condition_status
    if payload.is_active is not None:
        route.is_active = payload.is_active

    route.version_no += 1
    route.updated_by = current_user.user_id
    route.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(route)
    return _to_route_out(route, nagari, point)


@router.delete("/{route_id}", response_model=EvacuationRouteOut, status_code=status.HTTP_200_OK)
async def soft_delete_evacuation_route(
    route_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "D")),
    db: AsyncSession = Depends(get_db),
) -> EvacuationRouteOut:
    """Menonaktifkan jalur evakuasi (soft delete)."""
    route, nagari, point = await _get_route_bundle_or_404(db, route_id)
    enforce_inventory_nagari_scope(current_user, route.nagari_id)

    route.is_active = False
    route.updated_by = current_user.user_id
    route.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(route)
    return _to_route_out(route, nagari, point)
