from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import (
    AssemblyPoint,
    DrillAttendance,
    DrillSchedule,
    Nagari,
    ReadinessReport,
    Resident,
    User,
)
from app.schemas.drill import (
    DrillAttendanceCreateRequest,
    DrillAttendanceListResponse,
    DrillAttendanceOut,
    DrillRecapNagariItemOut,
    DrillRecapResponse,
    DrillScheduleCreateRequest,
    DrillScheduleListResponse,
    DrillScheduleOut,
    DrillScheduleUpdateRequest,
    DrillStatus,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/drills", tags=["Latihan Evakuasi & Rekap"])


def _calc_pct(part: int, whole: int) -> float:
    return round((part / whole) * 100.0, 2) if whole > 0 else 0.0


def _to_drill_out(
    drill: DrillSchedule,
    nagari: Nagari | None,
    coordinator: User | None,
    assembly_point: AssemblyPoint | None,
    *,
    attendance_count: int = 0,
    on_time_count: int = 0,
) -> DrillScheduleOut:
    return DrillScheduleOut(
        drill_id=drill.drill_id,
        nagari_id=drill.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        coordinator_id=drill.coordinator_id,
        coordinator_name=coordinator.full_name if coordinator else None,
        assembly_point_id=drill.assembly_point_id,
        assembly_point_name=assembly_point.point_name if assembly_point else None,
        title=drill.title,
        scheduled_at=drill.scheduled_at,
        golden_time_minutes=drill.golden_time_minutes,
        target_participants=drill.target_participants,
        drill_status=drill.drill_status,  # type: ignore[arg-type]
        attendance_count=attendance_count,
        on_time_count=on_time_count,
        on_time_percentage=_calc_pct(on_time_count, attendance_count),
        created_at=drill.created_at,
    )


def _to_attendance_out(
    att: DrillAttendance,
    recorded_by_name: str | None = None,
) -> DrillAttendanceOut:
    return DrillAttendanceOut(
        attendance_id=att.attendance_id,
        drill_id=att.drill_id,
        resident_id=att.resident_id,
        participant_name=att.participant_name,
        started_at=att.started_at,
        arrived_at=att.arrived_at,
        travel_minutes=float(att.travel_minutes) if att.travel_minutes is not None else None,
        is_on_time=att.is_on_time,
        recorded_by=att.recorded_by,
        recorded_by_name=recorded_by_name,
    )


async def _get_drill_bundle_or_404(
    db: AsyncSession, drill_id: int
) -> tuple[DrillSchedule, Nagari, User, AssemblyPoint]:
    row = (
        await db.execute(
            select(DrillSchedule, Nagari, User, AssemblyPoint)
            .join(Nagari, DrillSchedule.nagari_id == Nagari.nagari_id)
            .join(User, DrillSchedule.coordinator_id == User.user_id)
            .join(
                AssemblyPoint,
                DrillSchedule.assembly_point_id == AssemblyPoint.assembly_point_id,
            )
            .where(DrillSchedule.drill_id == drill_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Jadwal latihan #{drill_id} tidak ditemukan.",
            details={"drill_id": drill_id},
        )
    return row[0], row[1], row[2], row[3]


async def _validate_assembly_point_in_nagari(
    db: AsyncSession, assembly_point_id: int, nagari_id: str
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
            message="Titik kumpul harus berada di nagari yang sama dengan jadwal latihan.",
            details={
                "assembly_point_nagari_id": point.nagari_id,
                "target_nagari_id": nagari_id,
            },
        )
    return point


def _compute_travel_minutes(
    *,
    arrived_at: datetime,
    started_at: datetime | None,
    manual_travel_minutes: float | None,
    drill_scheduled_at: datetime,
) -> Decimal:
    """Menghitung travel_minutes otomatis dari selisih waktu atau nilai manual."""
    if started_at is not None:
        diff_seconds = (arrived_at - started_at).total_seconds()
        if diff_seconds < 0:
            raise SiagaDASException(
                status_code=400,
                code="VALIDATION_ERROR",
                message="Waktu tiba (arrived_at) tidak boleh lebih awal dari waktu berangkat (started_at).",
            )
        return (Decimal(str(diff_seconds)) / Decimal("60")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    if manual_travel_minutes is not None:
        return Decimal(str(manual_travel_minutes)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    diff_seconds = (arrived_at - drill_scheduled_at).total_seconds()
    if diff_seconds < 0:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Waktu tiba (arrived_at) tidak boleh lebih awal dari jadwal mulai latihan.",
        )
    return (Decimal(str(diff_seconds)) / Decimal("60")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


@router.get("/recap", response_model=DrillRecapResponse, status_code=status.HTTP_200_OK)
async def get_drill_recap(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    period_year: int | None = Query(default=None, ge=2026, le=2100),
    current_user: AuthenticatedUser = Depends(require_permission("drill", "R")),
    db: AsyncSession = Depends(get_db),
) -> DrillRecapResponse:
    """Menghitung rekap persentase tepat waktu peserta dan keaktifan nagari."""
    nagari_filters: list[Any] = [Nagari.is_active.is_(True)]
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        nagari_filters.append(Nagari.nagari_id == scoped_nagari_id)
    if das_id:
        nagari_filters.append(Nagari.das_id == das_id)

    nagaris = (
        await db.execute(select(Nagari).where(*nagari_filters).order_by(Nagari.nagari_id.asc()))
    ).scalars().all()
    if not nagaris:
        return DrillRecapResponse(
            total_drills=0,
            total_participants=0,
            on_time_participants=0,
            overall_on_time_percentage=0.0,
            active_nagaris_count=0,
            total_nagaris_in_scope=0,
            nagari_activity_percentage=0.0,
            per_nagari=[],
        )

    nagari_ids = [n.nagari_id for n in nagaris]

    drill_filters: list[Any] = [
        DrillSchedule.nagari_id.in_(nagari_ids),
        DrillSchedule.drill_status != "CANCELLED",
    ]
    if period_year is not None:
        drill_filters.append(func.extract("year", DrillSchedule.scheduled_at) == period_year)

    drills = (await db.execute(select(DrillSchedule).where(*drill_filters))).scalars().all()
    drill_counts: dict[str, int] = defaultdict(int)
    completed_counts: dict[str, int] = defaultdict(int)
    drill_to_nagari: dict[int, str] = {}
    for d in drills:
        drill_counts[d.nagari_id] += 1
        if d.drill_status == "COMPLETED":
            completed_counts[d.nagari_id] += 1
        drill_to_nagari[d.drill_id] = d.nagari_id

    participant_counts: dict[str, int] = defaultdict(int)
    on_time_counts: dict[str, int] = defaultdict(int)
    if drill_to_nagari:
        att_rows = (
            await db.execute(
                select(DrillAttendance.drill_id, DrillAttendance.is_on_time).where(
                    DrillAttendance.drill_id.in_(list(drill_to_nagari.keys()))
                )
            )
        ).all()
        for d_id, is_on_time in att_rows:
            n_id = drill_to_nagari[d_id]
            participant_counts[n_id] += 1
            if is_on_time:
                on_time_counts[n_id] += 1

    rep_filters: list[Any] = [ReadinessReport.nagari_id.in_(nagari_ids)]
    if period_year is not None:
        rep_filters.append(ReadinessReport.period_year == period_year)
    rep_rows = (
        await db.execute(
            select(ReadinessReport.nagari_id, func.count(ReadinessReport.readiness_report_id))
            .where(*rep_filters)
            .group_by(ReadinessReport.nagari_id)
        )
    ).all()
    rep_counts = {n_id: cnt for n_id, cnt in rep_rows}

    per_nagari: list[DrillRecapNagariItemOut] = []
    total_drills = 0
    total_participants = 0
    on_time_participants = 0
    active_nagaris_count = 0

    for nag in nagaris:
        n_id = nag.nagari_id
        d_cnt = drill_counts[n_id]
        c_cnt = completed_counts[n_id]
        p_cnt = participant_counts[n_id]
        o_cnt = on_time_counts[n_id]
        r_cnt = rep_counts.get(n_id, 0)
        is_act = d_cnt > 0 or r_cnt > 0

        total_drills += d_cnt
        total_participants += p_cnt
        on_time_participants += o_cnt
        if is_act:
            active_nagaris_count += 1

        per_nagari.append(
            DrillRecapNagariItemOut(
                nagari_id=n_id,
                nagari_name=nag.nagari_name,
                das_id=nag.das_id,
                total_drills=d_cnt,
                completed_drills=c_cnt,
                total_participants=p_cnt,
                on_time_participants=o_cnt,
                on_time_percentage=_calc_pct(o_cnt, p_cnt),
                readiness_reports_count=r_cnt,
                is_active_nagari=is_act,
            )
        )

    total_n = len(nagaris)
    return DrillRecapResponse(
        total_drills=total_drills,
        total_participants=total_participants,
        on_time_participants=on_time_participants,
        overall_on_time_percentage=_calc_pct(on_time_participants, total_participants),
        active_nagaris_count=active_nagaris_count,
        total_nagaris_in_scope=total_n,
        nagari_activity_percentage=_calc_pct(active_nagaris_count, total_n),
        per_nagari=per_nagari,
    )


@router.get("", response_model=DrillScheduleListResponse, status_code=status.HTTP_200_OK)
async def list_drill_schedules(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    drill_status: DrillStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("drill", "R")),
    db: AsyncSession = Depends(get_db),
) -> DrillScheduleListResponse:
    """Mengambil daftar jadwal latihan evakuasi beserta ringkasan kehadiran."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(DrillSchedule.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if drill_status is not None:
        filters.append(DrillSchedule.drill_status == drill_status)

    count_stmt = (
        select(func.count(DrillSchedule.drill_id))
        .select_from(DrillSchedule)
        .join(Nagari, DrillSchedule.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(DrillSchedule, Nagari, User, AssemblyPoint)
        .join(Nagari, DrillSchedule.nagari_id == Nagari.nagari_id)
        .join(User, DrillSchedule.coordinator_id == User.user_id)
        .join(
            AssemblyPoint,
            DrillSchedule.assembly_point_id == AssemblyPoint.assembly_point_id,
        )
        .order_by(DrillSchedule.scheduled_at.desc(), DrillSchedule.drill_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()

    drill_ids = [d.drill_id for d, _n, _u, _ap in rows]
    att_stats: dict[int, tuple[int, int]] = {}
    if drill_ids:
        att_rows = (
            await db.execute(
                select(DrillAttendance.drill_id, DrillAttendance.is_on_time).where(
                    DrillAttendance.drill_id.in_(drill_ids)
                )
            )
        ).all()
        counts_map: dict[int, list[int]] = defaultdict(lambda: [0, 0])
        for d_id, on_time in att_rows:
            counts_map[d_id][0] += 1
            if on_time:
                counts_map[d_id][1] += 1
        att_stats = {d_id: (vals[0], vals[1]) for d_id, vals in counts_map.items()}

    items = [
        _to_drill_out(
            d,
            n,
            u,
            ap,
            attendance_count=att_stats.get(d.drill_id, (0, 0))[0],
            on_time_count=att_stats.get(d.drill_id, (0, 0))[1],
        )
        for d, n, u, ap in rows
    ]
    return DrillScheduleListResponse(total=total, limit=limit, offset=offset, items=items)


@router.post("", response_model=DrillScheduleOut, status_code=status.HTTP_201_CREATED)
async def create_drill_schedule(
    payload: DrillScheduleCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("drill", "C")),
    db: AsyncSession = Depends(get_db),
) -> DrillScheduleOut:
    """Membuat jadwal latihan evakuasi baru (khusus Koordinator Relawan A4_KOORD)."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)
    point = await _validate_assembly_point_in_nagari(
        db, payload.assembly_point_id, target_nagari_id
    )
    coordinator = (
        await db.execute(select(User).where(User.user_id == current_user.user_id))
    ).scalar_one_or_none()

    drill = DrillSchedule(
        nagari_id=target_nagari_id,
        coordinator_id=current_user.user_id,
        assembly_point_id=payload.assembly_point_id,
        title=payload.title.strip(),
        scheduled_at=payload.scheduled_at,
        golden_time_minutes=payload.golden_time_minutes,
        target_participants=payload.target_participants,
        drill_status=payload.drill_status,
        created_at=datetime.now(timezone.utc),
    )
    db.add(drill)
    await db.commit()
    await db.refresh(drill)
    return _to_drill_out(drill, nagari, coordinator, point)


@router.patch("/{drill_id}", response_model=DrillScheduleOut, status_code=status.HTTP_200_OK)
async def update_drill_schedule(
    drill_id: int,
    payload: DrillScheduleUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("drill", "U")),
    db: AsyncSession = Depends(get_db),
) -> DrillScheduleOut:
    """Memperbarui jadwal latihan dan menyinkronkan status tepat waktu jika golden time berubah."""
    drill, nagari, coordinator, point = await _get_drill_bundle_or_404(db, drill_id)
    enforce_inventory_nagari_scope(current_user, drill.nagari_id)

    fields_set = payload.model_fields_set
    if payload.assembly_point_id is not None and payload.assembly_point_id != drill.assembly_point_id:
        point = await _validate_assembly_point_in_nagari(
            db, payload.assembly_point_id, drill.nagari_id
        )
        drill.assembly_point_id = payload.assembly_point_id
    if payload.title is not None:
        drill.title = payload.title.strip()
    if payload.scheduled_at is not None:
        drill.scheduled_at = payload.scheduled_at
    if "target_participants" in fields_set:
        drill.target_participants = payload.target_participants
    if payload.drill_status is not None:
        drill.drill_status = payload.drill_status

    if payload.golden_time_minutes is not None and payload.golden_time_minutes != drill.golden_time_minutes:
        drill.golden_time_minutes = payload.golden_time_minutes
        existing_att = (
            await db.execute(
                select(DrillAttendance).where(DrillAttendance.drill_id == drill_id)
            )
        ).scalars().all()
        gt = Decimal(drill.golden_time_minutes)
        for att in existing_att:
            if att.travel_minutes is not None:
                att.is_on_time = att.travel_minutes <= gt

    await db.commit()
    await db.refresh(drill)

    att_rows = (
        await db.execute(
            select(DrillAttendance.is_on_time).where(DrillAttendance.drill_id == drill_id)
        )
    ).scalars().all()
    att_cnt = len(att_rows)
    on_time_cnt = sum(1 for flag in att_rows if flag)
    return _to_drill_out(
        drill,
        nagari,
        coordinator,
        point,
        attendance_count=att_cnt,
        on_time_count=on_time_cnt,
    )


@router.get(
    "/{drill_id}/attendances",
    response_model=DrillAttendanceListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_drill_attendances(
    drill_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("drill", "R")),
    db: AsyncSession = Depends(get_db),
) -> DrillAttendanceListResponse:
    """Mengambil daftar pencatatan kehadiran peserta (t_drill_attendance) untuk satu latihan."""
    drill, _nagari, _coord, _point = await _get_drill_bundle_or_404(db, drill_id)
    enforce_inventory_nagari_scope(current_user, drill.nagari_id)

    rows = (
        await db.execute(
            select(DrillAttendance, User.full_name)
            .join(User, DrillAttendance.recorded_by == User.user_id)
            .where(DrillAttendance.drill_id == drill_id)
            .order_by(DrillAttendance.attendance_id.desc())
        )
    ).all()

    total = len(rows)
    on_time_count = sum(1 for att, _name in rows if att.is_on_time)
    late_count = total - on_time_count
    return DrillAttendanceListResponse(
        total=total,
        drill_id=drill.drill_id,
        golden_time_minutes=drill.golden_time_minutes,
        on_time_count=on_time_count,
        late_count=late_count,
        on_time_percentage=_calc_pct(on_time_count, total),
        items=[_to_attendance_out(att, rec_name) for att, rec_name in rows],
    )


@router.post(
    "/{drill_id}/attendances",
    response_model=DrillAttendanceOut,
    status_code=status.HTTP_201_CREATED,
)
async def record_drill_attendance(
    drill_id: int,
    payload: DrillAttendanceCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("drill", "E")),
    db: AsyncSession = Depends(get_db),
) -> DrillAttendanceOut:
    """Mencatat kedatangan peserta ('Catat Tiba') beserta kalkulasi otomatis travel_minutes & is_on_time."""
    drill, _nagari, _coord, _point = await _get_drill_bundle_or_404(db, drill_id)
    enforce_inventory_nagari_scope(current_user, drill.nagari_id)

    if drill.drill_status == "CANCELLED":
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="Tidak dapat mencatat kehadiran pada latihan yang berstatus CANCELLED.",
        )

    participant_name = (payload.participant_name or "").strip()
    if payload.resident_id is not None:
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
        if resident.nagari_id != drill.nagari_id:
            raise SiagaDASException(
                status_code=400,
                code="VALIDATION_ERROR",
                message="Penduduk bukan berasal dari nagari tempat latihan dilaksanakan.",
                details={
                    "resident_nagari_id": resident.nagari_id,
                    "drill_nagari_id": drill.nagari_id,
                },
            )
        if not participant_name:
            participant_name = resident.full_name
    elif not participant_name:
        raise SiagaDASException(
            status_code=400,
            code="VALIDATION_ERROR",
            message="participant_name wajib diisi apabila resident_id tidak disertakan.",
        )

    travel_minutes = _compute_travel_minutes(
        arrived_at=payload.arrived_at,
        started_at=payload.started_at,
        manual_travel_minutes=payload.travel_minutes,
        drill_scheduled_at=drill.scheduled_at,
    )
    is_on_time = travel_minutes <= Decimal(drill.golden_time_minutes)

    attendance = DrillAttendance(
        drill_id=drill.drill_id,
        resident_id=payload.resident_id,
        participant_name=participant_name,
        started_at=payload.started_at,
        arrived_at=payload.arrived_at,
        travel_minutes=travel_minutes,
        is_on_time=is_on_time,
        recorded_by=current_user.user_id,
    )
    db.add(attendance)
    await db.commit()
    await db.refresh(attendance)

    recorder_name = (
        await db.execute(select(User.full_name).where(User.user_id == current_user.user_id))
    ).scalar_one_or_none()
    return _to_attendance_out(attendance, recorder_name)
