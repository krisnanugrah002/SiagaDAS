from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import CriticalAsset, Nagari
from app.schemas.inventory import (
    AssetCategory,
    CriticalAssetCreateRequest,
    CriticalAssetListResponse,
    CriticalAssetOut,
    CriticalAssetUpdateRequest,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/critical-assets", tags=["Aset Kritis"])


def _to_asset_out(
    asset: CriticalAsset,
    nagari: Nagari | None = None,
) -> CriticalAssetOut:
    return CriticalAssetOut(
        asset_id=asset.asset_id,
        nagari_id=asset.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        asset_name=asset.asset_name,
        asset_category=asset.asset_category,  # type: ignore[arg-type]
        latitude=float(asset.latitude),
        longitude=float(asset.longitude),
        capacity=asset.capacity,
        notes=asset.notes,
        is_active=asset.is_active,
    )


async def _get_asset_or_404(
    db: AsyncSession, asset_id: int
) -> tuple[CriticalAsset, Nagari]:
    row = (
        await db.execute(
            select(CriticalAsset, Nagari)
            .join(Nagari, CriticalAsset.nagari_id == Nagari.nagari_id)
            .where(CriticalAsset.asset_id == asset_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Aset kritis #{asset_id} tidak ditemukan.",
            details={"asset_id": asset_id},
        )
    return row[0], row[1]


@router.get("", response_model=CriticalAssetListResponse, status_code=status.HTTP_200_OK)
async def list_critical_assets(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    asset_category: AssetCategory | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "R")),
    db: AsyncSession = Depends(get_db),
) -> CriticalAssetListResponse:
    """Mengambil daftar aset kritis (sekolah, puskesmas, rumah ibadah, jembatan, dll.)."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(CriticalAsset.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if asset_category:
        filters.append(CriticalAsset.asset_category == asset_category)
    if is_active is not None:
        filters.append(CriticalAsset.is_active.is_(is_active))
    if search and search.strip():
        filters.append(CriticalAsset.asset_name.ilike(f"%{search.strip()}%"))

    count_stmt = (
        select(func.count(CriticalAsset.asset_id))
        .select_from(CriticalAsset)
        .join(Nagari, CriticalAsset.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(CriticalAsset, Nagari)
        .join(Nagari, CriticalAsset.nagari_id == Nagari.nagari_id)
        .order_by(CriticalAsset.asset_id.asc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    return CriticalAssetListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_asset_out(a, n) for a, n in rows],
    )


@router.post("", response_model=CriticalAssetOut, status_code=status.HTTP_201_CREATED)
async def create_critical_asset(
    payload: CriticalAssetCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "C")),
    db: AsyncSession = Depends(get_db),
) -> CriticalAssetOut:
    """Menambahkan aset kritis baru pada nagari terkait."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)

    asset = CriticalAsset(
        nagari_id=target_nagari_id,
        asset_name=payload.asset_name.strip(),
        asset_category=payload.asset_category,
        latitude=payload.latitude,
        longitude=payload.longitude,
        capacity=payload.capacity,
        notes=payload.notes,
        is_active=True,
    )
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    return _to_asset_out(asset, nagari)


@router.patch("/{asset_id}", response_model=CriticalAssetOut, status_code=status.HTTP_200_OK)
async def update_critical_asset(
    asset_id: int,
    payload: CriticalAssetUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "U")),
    db: AsyncSession = Depends(get_db),
) -> CriticalAssetOut:
    """Memperbarui data aset kritis."""
    asset, nagari = await _get_asset_or_404(db, asset_id)
    enforce_inventory_nagari_scope(current_user, asset.nagari_id)

    fields_set = payload.model_fields_set
    if payload.nagari_id is not None:
        target_nagari_id = payload.nagari_id.strip()
        if target_nagari_id != asset.nagari_id:
            enforce_inventory_nagari_scope(current_user, target_nagari_id)
            nagari = await get_active_nagari_or_404(db, target_nagari_id)
            asset.nagari_id = target_nagari_id
    if payload.asset_name is not None:
        asset.asset_name = payload.asset_name.strip()
    if payload.asset_category is not None:
        asset.asset_category = payload.asset_category
    if payload.latitude is not None:
        asset.latitude = payload.latitude  # type: ignore[assignment]
    if payload.longitude is not None:
        asset.longitude = payload.longitude  # type: ignore[assignment]
    if "capacity" in fields_set:
        asset.capacity = payload.capacity
    if "notes" in fields_set:
        asset.notes = payload.notes
    if payload.is_active is not None:
        asset.is_active = payload.is_active

    await db.commit()
    await db.refresh(asset)
    return _to_asset_out(asset, nagari)


@router.delete("/{asset_id}", response_model=CriticalAssetOut, status_code=status.HTTP_200_OK)
async def soft_delete_critical_asset(
    asset_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("evacuation", "D")),
    db: AsyncSession = Depends(get_db),
) -> CriticalAssetOut:
    """Menonaktifkan aset kritis (soft delete)."""
    asset, nagari = await _get_asset_or_404(db, asset_id)
    enforce_inventory_nagari_scope(current_user, asset.nagari_id)

    asset.is_active = False
    await db.commit()
    await db.refresh(asset)
    return _to_asset_out(asset, nagari)
