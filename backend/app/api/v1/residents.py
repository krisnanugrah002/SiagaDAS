import csv
import io
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Nagari, Resident, VolunteerAssignment
from app.schemas.inventory import (
    CommCategory,
    ResidentCreateRequest,
    ResidentImportErrorItem,
    ResidentImportResponse,
    ResidentListResponse,
    ResidentOut,
    ResidentUpdateRequest,
    VulnerabilityType,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/residents", tags=["Inventaris Penduduk"])


def _to_resident_out(
    resident: Resident,
    nagari: Nagari | None = None,
    *,
    mask_pii: bool = False,
) -> ResidentOut:
    return ResidentOut(
        resident_id=resident.resident_id,
        nagari_id=resident.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        dusun_name=resident.dusun_name,
        full_name=resident.full_name,
        comm_category=resident.comm_category,  # type: ignore[arg-type]
        phone_number=None if mask_pii else resident.phone_number,
        wa_opt_in_status=resident.wa_opt_in_status,  # type: ignore[arg-type]
        wa_last_verified_at=resident.wa_last_verified_at,
        is_vulnerable=resident.is_vulnerable,
        vulnerability_type=resident.vulnerability_type,  # type: ignore[arg-type]
        notes=resident.notes,
        is_active=resident.is_active,
        updated_by=resident.updated_by,
        updated_at=resident.updated_at,
    )


def _build_resident_filters(
    *,
    current_user: AuthenticatedUser,
    comm_category: CommCategory | None,
    vulnerability_type: VulnerabilityType | None,
    nagari_id: str | None,
    das_id: str | None,
    is_vulnerable: bool | None,
    is_active: bool | None,
    search: str | None,
) -> list[Any]:
    filters: list[Any] = []

    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(Resident.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if current_user.role_code == "A4":
        assigned_resident_ids = select(VolunteerAssignment.resident_id).where(
            VolunteerAssignment.volunteer_user_id == current_user.user_id,
            VolunteerAssignment.is_active.is_(True),
        )
        filters.append(Resident.resident_id.in_(assigned_resident_ids))

    if comm_category:
        filters.append(Resident.comm_category == comm_category)
    if vulnerability_type:
        filters.append(Resident.vulnerability_type == vulnerability_type)
    if is_vulnerable is not None:
        filters.append(Resident.is_vulnerable.is_(is_vulnerable))
    if is_active is not None:
        filters.append(Resident.is_active.is_(is_active))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        search_clauses = [
            Resident.full_name.ilike(pattern),
            Resident.dusun_name.ilike(pattern),
        ]
        if current_user.role_code != "A6":
            search_clauses.append(Resident.phone_number.ilike(pattern))
        filters.append(or_(*search_clauses))

    return filters


async def _get_resident_or_404(
    db: AsyncSession, resident_id: int
) -> tuple[Resident, Nagari]:
    row = (
        await db.execute(
            select(Resident, Nagari)
            .join(Nagari, Resident.nagari_id == Nagari.nagari_id)
            .where(Resident.resident_id == resident_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Data penduduk #{resident_id} tidak ditemukan.",
            details={"resident_id": resident_id},
        )
    return row[0], row[1]


def _parse_bool_cell(raw_value: str | None, *, default: bool = False) -> bool:
    if raw_value is None or raw_value.strip() == "":
        return default
    normalized = raw_value.strip().lower()
    if normalized in {"1", "true", "ya", "yes", "y", "t"}:
        return True
    if normalized in {"0", "false", "tidak", "no", "n", "f"}:
        return False
    raise ValueError(f"Nilai boolean tidak valid: '{raw_value}'")


@router.get("", response_model=ResidentListResponse, status_code=status.HTTP_200_OK)
async def list_residents(
    comm_category: CommCategory | None = Query(default=None),
    vulnerability_type: VulnerabilityType | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    is_vulnerable: bool | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("resident", "R")),
    db: AsyncSession = Depends(get_db),
) -> ResidentListResponse:
    """Mengambil daftar penduduk terpapar dengan filter kategori, kerentanan, dan wilayah."""
    filters = _build_resident_filters(
        current_user=current_user,
        comm_category=comm_category,
        vulnerability_type=vulnerability_type,
        nagari_id=nagari_id,
        das_id=das_id,
        is_vulnerable=is_vulnerable,
        is_active=is_active,
        search=search,
    )

    count_stmt = (
        select(func.count(Resident.resident_id))
        .select_from(Resident)
        .join(Nagari, Resident.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(Resident, Nagari)
        .join(Nagari, Resident.nagari_id == Nagari.nagari_id)
        .order_by(Resident.resident_id.asc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    mask_pii = current_user.role_code == "A6"
    return ResidentListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_resident_out(r, n, mask_pii=mask_pii) for r, n in rows],
    )


@router.get("/export.csv", status_code=status.HTTP_200_OK)
async def export_residents_csv(
    comm_category: CommCategory | None = Query(default=None),
    vulnerability_type: VulnerabilityType | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    is_vulnerable: bool | None = Query(default=None),
    is_active: bool | None = Query(default=True),
    search: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("resident", "R")),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Mengekspor daftar penduduk (mengikuti filter aktif dan cakupan RBAC) ke CSV."""
    filters = _build_resident_filters(
        current_user=current_user,
        comm_category=comm_category,
        vulnerability_type=vulnerability_type,
        nagari_id=nagari_id,
        das_id=das_id,
        is_vulnerable=is_vulnerable,
        is_active=is_active,
        search=search,
    )
    stmt = (
        select(Resident, Nagari)
        .join(Nagari, Resident.nagari_id == Nagari.nagari_id)
        .order_by(Resident.resident_id.asc())
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    mask_pii = current_user.role_code == "A6"

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "resident_id",
            "nagari_id",
            "nagari_name",
            "das_id",
            "dusun_name",
            "full_name",
            "comm_category",
            "phone_number",
            "wa_opt_in_status",
            "is_vulnerable",
            "vulnerability_type",
            "notes",
            "is_active",
        ]
    )
    for resident, nagari in rows:
        writer.writerow(
            [
                resident.resident_id,
                resident.nagari_id,
                nagari.nagari_name,
                nagari.das_id,
                resident.dusun_name,
                resident.full_name,
                resident.comm_category,
                "" if mask_pii else (resident.phone_number or ""),
                resident.wa_opt_in_status,
                "true" if resident.is_vulnerable else "false",
                resident.vulnerability_type or "",
                resident.notes or "",
                "true" if resident.is_active else "false",
            ]
        )

    csv_bytes = io.BytesIO(buffer.getvalue().encode("utf-8-sig"))
    return StreamingResponse(
        csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="residents_export.csv"'},
    )


@router.post(
    "/import",
    response_model=ResidentImportResponse,
    status_code=status.HTTP_200_OK,
)
async def import_residents_csv(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(require_permission("resident", "C")),
    db: AsyncSession = Depends(get_db),
) -> ResidentImportResponse:
    """Mengimpor data penduduk secara massal dari berkas CSV (baris invalid dilewati)."""
    raw_bytes = await file.read()
    if not raw_bytes:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Berkas CSV kosong.",
        )

    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Berkas CSV harus menggunakan encoding UTF-8.",
        ) from exc

    reader = csv.DictReader(io.StringIO(decoded))
    required_columns = {"nagari_id", "dusun_name", "full_name", "comm_category"}
    if not reader.fieldnames:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Header CSV tidak ditemukan.",
        )
    normalized_headers = {h.strip() for h in reader.fieldnames if h}
    missing_headers = sorted(required_columns - normalized_headers)
    if missing_headers:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message=f"Kolom wajib CSV belum lengkap: {', '.join(missing_headers)}.",
            details={"missing_columns": missing_headers},
        )

    active_nagaris = set(
        (
            await db.execute(
                select(Nagari.nagari_id).where(Nagari.is_active.is_(True))
            )
        )
        .scalars()
        .all()
    )

    total_rows = 0
    imported_count = 0
    errors: list[ResidentImportErrorItem] = []
    now = datetime.now(timezone.utc)

    for row_number, raw_row in enumerate(reader, start=2):
        cleaned_row = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in raw_row.items()
            if k is not None
        }
        if not any(cleaned_row.values()):
            continue

        total_rows += 1
        try:
            row_nagari_id = cleaned_row.get("nagari_id", "")
            if current_user.role_code == "A3" and row_nagari_id != current_user.nagari_id:
                raise ValueError(
                    f"nagari_id '{row_nagari_id}' di luar cakupan Perangkat Nagari ({current_user.nagari_id})"
                )
            if row_nagari_id not in active_nagaris:
                raise ValueError(f"nagari_id '{row_nagari_id}' tidak ditemukan atau tidak aktif")

            vuln_type_raw = cleaned_row.get("vulnerability_type") or None
            is_vuln = _parse_bool_cell(
                cleaned_row.get("is_vulnerable"),
                default=vuln_type_raw is not None,
            )
            wa_opt_raw = cleaned_row.get("wa_opt_in_status") or None

            validated = ResidentCreateRequest(
                nagari_id=row_nagari_id,
                dusun_name=cleaned_row.get("dusun_name", ""),
                full_name=cleaned_row.get("full_name", ""),
                comm_category=cleaned_row.get("comm_category", "").upper(),  # type: ignore[arg-type]
                phone_number=cleaned_row.get("phone_number") or None,
                wa_opt_in_status=wa_opt_raw.upper() if wa_opt_raw else None,  # type: ignore[arg-type]
                is_vulnerable=is_vuln,
                vulnerability_type=vuln_type_raw.upper() if vuln_type_raw else None,  # type: ignore[arg-type]
                notes=cleaned_row.get("notes") or None,
            )
            resident = Resident(
                nagari_id=validated.nagari_id,
                dusun_name=validated.dusun_name,
                full_name=validated.full_name,
                comm_category=validated.comm_category,
                phone_number=validated.phone_number,
                wa_opt_in_status=validated.wa_opt_in_status or "NOT_APPLICABLE",
                is_vulnerable=validated.is_vulnerable,
                vulnerability_type=validated.vulnerability_type,
                notes=validated.notes,
                is_active=True,
                updated_by=current_user.user_id,
                updated_at=now,
            )
            db.add(resident)
            imported_count += 1
        except (ValidationError, ValueError) as exc:
            errors.append(
                ResidentImportErrorItem(
                    row_number=row_number,
                    error=str(exc),
                    raw_data=cleaned_row,
                )
            )

    if imported_count > 0:
        await db.commit()

    return ResidentImportResponse(
        total_rows=total_rows,
        imported_count=imported_count,
        skipped_count=len(errors),
        errors=errors,
    )


@router.post("", response_model=ResidentOut, status_code=status.HTTP_201_CREATED)
async def create_resident(
    payload: ResidentCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("resident", "C")),
    db: AsyncSession = Depends(get_db),
) -> ResidentOut:
    """Menambahkan data penduduk baru (dibatasi cakupan nagari untuk A3)."""
    enforce_inventory_nagari_scope(current_user, payload.nagari_id)
    nagari = await get_active_nagari_or_404(db, payload.nagari_id)

    now = datetime.now(timezone.utc)
    resident = Resident(
        nagari_id=payload.nagari_id,
        dusun_name=payload.dusun_name,
        full_name=payload.full_name,
        comm_category=payload.comm_category,
        phone_number=payload.phone_number,
        wa_opt_in_status=payload.wa_opt_in_status or "NOT_APPLICABLE",
        is_vulnerable=payload.is_vulnerable,
        vulnerability_type=payload.vulnerability_type,
        notes=payload.notes,
        is_active=True,
        updated_by=current_user.user_id,
        updated_at=now,
    )
    db.add(resident)
    await db.commit()
    await db.refresh(resident)
    return _to_resident_out(resident, nagari)


@router.patch("/{resident_id}", response_model=ResidentOut, status_code=status.HTTP_200_OK)
async def update_resident(
    resident_id: int,
    payload: ResidentUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("resident", "U")),
    db: AsyncSession = Depends(get_db),
) -> ResidentOut:
    """Memperbarui data penduduk yang sudah ada."""
    resident, nagari = await _get_resident_or_404(db, resident_id)
    enforce_inventory_nagari_scope(current_user, resident.nagari_id)

    fields_set = payload.model_fields_set
    target_nagari_id = payload.nagari_id.strip() if payload.nagari_id is not None else resident.nagari_id
    if target_nagari_id != resident.nagari_id:
        enforce_inventory_nagari_scope(current_user, target_nagari_id)
        nagari = await get_active_nagari_or_404(db, target_nagari_id)

    next_comm_category = payload.comm_category or resident.comm_category
    next_phone = (
        payload.phone_number
        if "phone_number" in fields_set
        else resident.phone_number
    )
    if next_comm_category == "NO_PHONE" and "phone_number" not in fields_set:
        next_phone = None

    if "wa_opt_in_status" in fields_set and payload.wa_opt_in_status is not None:
        next_wa_status = payload.wa_opt_in_status
    elif payload.comm_category is not None and payload.comm_category != resident.comm_category:
        next_wa_status = "PENDING" if next_comm_category == "WHATSAPP" else "NOT_APPLICABLE"
    else:
        next_wa_status = resident.wa_opt_in_status

    next_vuln_type = (
        payload.vulnerability_type
        if "vulnerability_type" in fields_set
        else resident.vulnerability_type
    )
    next_is_vulnerable = (
        payload.is_vulnerable
        if payload.is_vulnerable is not None
        else resident.is_vulnerable
    )
    next_notes = payload.notes if "notes" in fields_set else resident.notes

    try:
        validated = ResidentCreateRequest(
            nagari_id=target_nagari_id,
            dusun_name=payload.dusun_name if payload.dusun_name is not None else resident.dusun_name,
            full_name=payload.full_name if payload.full_name is not None else resident.full_name,
            comm_category=next_comm_category,  # type: ignore[arg-type]
            phone_number=next_phone,
            wa_opt_in_status=next_wa_status,  # type: ignore[arg-type]
            is_vulnerable=next_is_vulnerable,
            vulnerability_type=next_vuln_type,  # type: ignore[arg-type]
            notes=next_notes,
        )
    except ValidationError as exc:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message=exc.errors()[0].get("msg", "Data pembaruan penduduk tidak valid."),
        ) from exc

    resident.nagari_id = validated.nagari_id
    resident.dusun_name = validated.dusun_name
    resident.full_name = validated.full_name
    resident.comm_category = validated.comm_category
    resident.phone_number = validated.phone_number
    resident.wa_opt_in_status = validated.wa_opt_in_status or "NOT_APPLICABLE"
    resident.is_vulnerable = validated.is_vulnerable
    resident.vulnerability_type = validated.vulnerability_type
    resident.notes = validated.notes
    if payload.is_active is not None:
        resident.is_active = payload.is_active
    resident.updated_by = current_user.user_id
    resident.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(resident)
    return _to_resident_out(resident, nagari)


@router.delete("/{resident_id}", response_model=ResidentOut, status_code=status.HTTP_200_OK)
async def soft_delete_resident(
    resident_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("resident", "D")),
    db: AsyncSession = Depends(get_db),
) -> ResidentOut:
    """Menonaktifkan data penduduk (soft delete agar integritas riwayat pengiriman terjaga)."""
    resident, nagari = await _get_resident_or_404(db, resident_id)
    enforce_inventory_nagari_scope(current_user, resident.nagari_id)

    resident.is_active = False
    resident.updated_by = current_user.user_id
    resident.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(resident)
    return _to_resident_out(resident, nagari)
