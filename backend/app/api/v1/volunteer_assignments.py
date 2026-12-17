from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Nagari, Resident, Role, User, VolunteerAssignment
from app.schemas.inventory import (
    VolunteerAssignmentCreateRequest,
    VolunteerAssignmentListResponse,
    VolunteerAssignmentOut,
    VolunteerAssignmentUpdateRequest,
    VolunteerUserOptionListResponse,
    VolunteerUserOptionOut,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/volunteer-assignments", tags=["Pendampingan Relawan"])


def _to_assignment_out(
    assignment: VolunteerAssignment,
    nagari: Nagari | None,
    volunteer: User | None,
    resident: Resident | None,
    *,
    mask_pii: bool = False,
) -> VolunteerAssignmentOut:
    return VolunteerAssignmentOut(
        assignment_id=assignment.assignment_id,
        nagari_id=assignment.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        volunteer_user_id=assignment.volunteer_user_id,
        volunteer_name=volunteer.full_name if volunteer else None,
        volunteer_username=volunteer.username if volunteer else None,
        volunteer_phone=None if mask_pii else (volunteer.phone_number if volunteer else None),
        resident_id=assignment.resident_id,
        resident_name=resident.full_name if resident else None,
        resident_dusun=resident.dusun_name if resident else None,
        resident_comm_category=resident.comm_category if resident else None,
        resident_vulnerability_type=resident.vulnerability_type if resident else None,
        priority_level=assignment.priority_level,
        is_active=assignment.is_active,
        notes=assignment.notes,
        assigned_at=assignment.assigned_at,
    )


async def _get_valid_volunteer_or_error(
    db: AsyncSession, volunteer_user_id: int
) -> User:
    row = (
        await db.execute(
            select(User, Role)
            .join(Role, User.role_id == Role.role_id)
            .where(User.user_id == volunteer_user_id)
        )
    ).first()
    if row is None or not row[0].is_active:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Relawan #{volunteer_user_id} tidak ditemukan atau tidak aktif.",
            details={"volunteer_user_id": volunteer_user_id},
        )
    volunteer, role = row[0], row[1]
    if role.role_code not in ("A4", "A4_KOORD"):
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Pengguna yang ditugaskan harus memiliki peran Relawan (A4/A4_KOORD).",
            details={"volunteer_user_id": volunteer_user_id, "role_code": role.role_code},
        )
    return volunteer


async def _get_assignment_bundle_or_404(
    db: AsyncSession, assignment_id: int
) -> tuple[VolunteerAssignment, Nagari, User, Resident]:
    row = (
        await db.execute(
            select(VolunteerAssignment, Nagari, User, Resident)
            .join(Nagari, VolunteerAssignment.nagari_id == Nagari.nagari_id)
            .join(User, VolunteerAssignment.volunteer_user_id == User.user_id)
            .join(Resident, VolunteerAssignment.resident_id == Resident.resident_id)
            .where(VolunteerAssignment.assignment_id == assignment_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Penugasan relawan #{assignment_id} tidak ditemukan.",
            details={"assignment_id": assignment_id},
        )
    return row[0], row[1], row[2], row[3]


@router.get(
    "/volunteers",
    response_model=VolunteerUserOptionListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_eligible_volunteers(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("volunteer_assignment", "R")),
    db: AsyncSession = Depends(get_db),
) -> VolunteerUserOptionListResponse:
    """Mengambil daftar akun relawan aktif (A4/A4_KOORD) untuk dropdown penugasan."""
    filters: list[Any] = [
        User.is_active.is_(True),
        Role.role_code.in_(["A4", "A4_KOORD"]),
    ]
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(User.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(User.das_id == das_id)

    rows = (
        await db.execute(
            select(User, Role, Nagari)
            .join(Role, User.role_id == Role.role_id)
            .outerjoin(Nagari, User.nagari_id == Nagari.nagari_id)
            .where(*filters)
            .order_by(User.full_name.asc())
        )
    ).all()
    mask_pii = current_user.role_code == "A6"
    items = [
        VolunteerUserOptionOut(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_code=role.role_code,
            nagari_id=user.nagari_id,
            nagari_name=nagari.nagari_name if nagari else None,
            phone_number=None if mask_pii else user.phone_number,
            is_active=user.is_active,
        )
        for user, role, nagari in rows
    ]
    return VolunteerUserOptionListResponse(total=len(items), items=items)


@router.get("", response_model=VolunteerAssignmentListResponse, status_code=status.HTTP_200_OK)
async def list_volunteer_assignments(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    volunteer_user_id: int | None = Query(default=None),
    resident_id: int | None = Query(default=None),
    priority_level: int | None = Query(default=None, ge=1, le=3),
    is_active: bool | None = Query(default=True),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("volunteer_assignment", "R")),
    db: AsyncSession = Depends(get_db),
) -> VolunteerAssignmentListResponse:
    """Mengambil daftar pemetaan pendampingan relawan ke warga rentan."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(VolunteerAssignment.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if current_user.role_code == "A4":
        filters.append(VolunteerAssignment.volunteer_user_id == current_user.user_id)
    elif volunteer_user_id is not None:
        filters.append(VolunteerAssignment.volunteer_user_id == volunteer_user_id)
    if resident_id is not None:
        filters.append(VolunteerAssignment.resident_id == resident_id)
    if priority_level is not None:
        filters.append(VolunteerAssignment.priority_level == priority_level)
    if is_active is not None:
        filters.append(VolunteerAssignment.is_active.is_(is_active))

    count_stmt = (
        select(func.count(VolunteerAssignment.assignment_id))
        .select_from(VolunteerAssignment)
        .join(Nagari, VolunteerAssignment.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(VolunteerAssignment, Nagari, User, Resident)
        .join(Nagari, VolunteerAssignment.nagari_id == Nagari.nagari_id)
        .join(User, VolunteerAssignment.volunteer_user_id == User.user_id)
        .join(Resident, VolunteerAssignment.resident_id == Resident.resident_id)
        .order_by(VolunteerAssignment.priority_level.asc(), VolunteerAssignment.assignment_id.asc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    mask_pii = current_user.role_code == "A6"
    return VolunteerAssignmentListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_assignment_out(a, n, u, r, mask_pii=mask_pii) for a, n, u, r in rows],
    )


@router.post("", response_model=VolunteerAssignmentOut, status_code=status.HTTP_201_CREATED)
async def create_volunteer_assignment(
    payload: VolunteerAssignmentCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("volunteer_assignment", "C")),
    db: AsyncSession = Depends(get_db),
) -> VolunteerAssignmentOut:
    """Membuat penugasan baru antara relawan dan warga rentan."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)

    volunteer = await _get_valid_volunteer_or_error(db, payload.volunteer_user_id)
    resident = (
        await db.execute(
            select(Resident).where(
                Resident.resident_id == payload.resident_id,
                Resident.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if resident is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Penduduk #{payload.resident_id} tidak ditemukan atau tidak aktif.",
            details={"resident_id": payload.resident_id},
        )
    if resident.nagari_id != target_nagari_id:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Penduduk harus berada pada nagari yang sama dengan penugasan.",
            details={
                "resident_nagari_id": resident.nagari_id,
                "target_nagari_id": target_nagari_id,
            },
        )

    existing = (
        await db.execute(
            select(VolunteerAssignment).where(
                VolunteerAssignment.volunteer_user_id == payload.volunteer_user_id,
                VolunteerAssignment.resident_id == payload.resident_id,
                VolunteerAssignment.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise SiagaDASException(
            status_code=409,
            code="DUPLICATE_RECORD",
            message="Penduduk tersebut sudah ditugaskan ke relawan yang sama dan masih aktif.",
            details={"assignment_id": existing.assignment_id},
        )

    assignment = VolunteerAssignment(
        nagari_id=target_nagari_id,
        volunteer_user_id=payload.volunteer_user_id,
        resident_id=payload.resident_id,
        priority_level=payload.priority_level,
        is_active=True,
        notes=payload.notes,
        assigned_at=datetime.now(timezone.utc),
    )
    db.add(assignment)
    await db.commit()
    await db.refresh(assignment)
    return _to_assignment_out(assignment, nagari, volunteer, resident)


@router.patch("/{assignment_id}", response_model=VolunteerAssignmentOut, status_code=status.HTTP_200_OK)
async def update_volunteer_assignment(
    assignment_id: int,
    payload: VolunteerAssignmentUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("volunteer_assignment", "U")),
    db: AsyncSession = Depends(get_db),
) -> VolunteerAssignmentOut:
    """Memperbarui prioritas, relawan, catatan, atau status aktif penugasan."""
    assignment, nagari, volunteer, resident = await _get_assignment_bundle_or_404(db, assignment_id)
    enforce_inventory_nagari_scope(current_user, assignment.nagari_id)

    fields_set = payload.model_fields_set
    if payload.volunteer_user_id is not None and payload.volunteer_user_id != assignment.volunteer_user_id:
        volunteer = await _get_valid_volunteer_or_error(db, payload.volunteer_user_id)
        duplicate = (
            await db.execute(
                select(VolunteerAssignment).where(
                    VolunteerAssignment.volunteer_user_id == payload.volunteer_user_id,
                    VolunteerAssignment.resident_id == assignment.resident_id,
                    VolunteerAssignment.is_active.is_(True),
                    VolunteerAssignment.assignment_id != assignment_id,
                )
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            raise SiagaDASException(
                status_code=409,
                code="DUPLICATE_RECORD",
                message="Relawan pengganti sudah memiliki penugasan aktif untuk penduduk ini.",
            )
        assignment.volunteer_user_id = payload.volunteer_user_id

    if payload.priority_level is not None:
        assignment.priority_level = payload.priority_level
    if "notes" in fields_set:
        assignment.notes = payload.notes
    if payload.is_active is not None:
        assignment.is_active = payload.is_active

    await db.commit()
    await db.refresh(assignment)
    return _to_assignment_out(assignment, nagari, volunteer, resident)


@router.delete("/{assignment_id}", response_model=VolunteerAssignmentOut, status_code=status.HTTP_200_OK)
async def soft_delete_volunteer_assignment(
    assignment_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("volunteer_assignment", "D")),
    db: AsyncSession = Depends(get_db),
) -> VolunteerAssignmentOut:
    """Menonaktifkan penugasan relawan (soft delete)."""
    assignment, nagari, volunteer, resident = await _get_assignment_bundle_or_404(db, assignment_id)
    enforce_inventory_nagari_scope(current_user, assignment.nagari_id)

    assignment.is_active = False
    await db.commit()
    await db.refresh(assignment)
    return _to_assignment_out(assignment, nagari, volunteer, resident)
