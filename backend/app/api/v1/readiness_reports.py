from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Nagari, ReadinessReport, User
from app.schemas.drill import (
    ReadinessReportCreateRequest,
    ReadinessReportListResponse,
    ReadinessReportOut,
    ReadinessReportUpdateRequest,
)
from app.services.inventory_scope import (
    enforce_inventory_nagari_scope,
    get_active_nagari_or_404,
    resolve_scoped_nagari_filter,
)

router = APIRouter(prefix="/readiness-reports", tags=["Laporan Kesiapsiagaan Nagari"])


def _to_report_out(
    report: ReadinessReport,
    nagari: Nagari | None = None,
    submitter: User | None = None,
) -> ReadinessReportOut:
    return ReadinessReportOut(
        readiness_report_id=report.readiness_report_id,
        nagari_id=report.nagari_id,
        nagari_name=nagari.nagari_name if nagari else None,
        das_id=nagari.das_id if nagari else None,
        submitted_by=report.submitted_by,
        submitted_by_name=submitter.full_name if submitter else None,
        period_year=report.period_year,
        period_month=report.period_month,
        route_check_status=report.route_check_status,  # type: ignore[arg-type]
        siren_check_status=report.siren_check_status,  # type: ignore[arg-type]
        volunteer_ready_count=report.volunteer_ready_count,
        summary_notes=report.summary_notes,
        submitted_at=report.submitted_at,
    )


@router.get("", response_model=ReadinessReportListResponse, status_code=status.HTTP_200_OK)
async def list_readiness_reports(
    nagari_id: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    period_year: int | None = Query(default=None, ge=2026, le=2100),
    period_month: int | None = Query(default=None, ge=1, le=12),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("readiness_report", "R")),
    db: AsyncSession = Depends(get_db),
) -> ReadinessReportListResponse:
    """Mengambil daftar laporan kesiapsiagaan bulanan nagari (t_readiness_report)."""
    filters: list[Any] = []
    scoped_nagari_id = resolve_scoped_nagari_filter(current_user, nagari_id)
    if scoped_nagari_id is not None:
        filters.append(ReadinessReport.nagari_id == scoped_nagari_id)
    if das_id:
        filters.append(Nagari.das_id == das_id)
    if period_year is not None:
        filters.append(ReadinessReport.period_year == period_year)
    if period_month is not None:
        filters.append(ReadinessReport.period_month == period_month)

    count_stmt = (
        select(func.count(ReadinessReport.readiness_report_id))
        .select_from(ReadinessReport)
        .join(Nagari, ReadinessReport.nagari_id == Nagari.nagari_id)
    )
    stmt = (
        select(ReadinessReport, Nagari, User)
        .join(Nagari, ReadinessReport.nagari_id == Nagari.nagari_id)
        .join(User, ReadinessReport.submitted_by == User.user_id)
        .order_by(
            ReadinessReport.period_year.desc(),
            ReadinessReport.period_month.desc(),
            ReadinessReport.readiness_report_id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
        stmt = stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (await db.execute(stmt)).all()
    return ReadinessReportListResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[_to_report_out(r, n, u) for r, n, u in rows],
    )


@router.post("", response_model=ReadinessReportOut, status_code=status.HTTP_201_CREATED)
async def create_readiness_report(
    payload: ReadinessReportCreateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("readiness_report", "C")),
    db: AsyncSession = Depends(get_db),
) -> ReadinessReportOut:
    """Mengirim laporan kesiapsiagaan bulanan (khusus Perangkat Nagari A3, unik per nagari+bulan)."""
    target_nagari_id = payload.nagari_id.strip()
    enforce_inventory_nagari_scope(current_user, target_nagari_id)
    nagari = await get_active_nagari_or_404(db, target_nagari_id)

    duplicate = (
        await db.execute(
            select(ReadinessReport).where(
                ReadinessReport.nagari_id == target_nagari_id,
                ReadinessReport.period_year == payload.period_year,
                ReadinessReport.period_month == payload.period_month,
            )
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise SiagaDASException(
            status_code=409,
            code="CONFLICT",
            message=(
                f"Laporan kesiapsiagaan nagari '{target_nagari_id}' untuk periode "
                f"{payload.period_month:02d}/{payload.period_year} sudah ada. Gunakan PATCH untuk koreksi."
            ),
            details={"readiness_report_id": duplicate.readiness_report_id},
        )

    submitter = (
        await db.execute(select(User).where(User.user_id == current_user.user_id))
    ).scalar_one_or_none()

    report = ReadinessReport(
        nagari_id=target_nagari_id,
        submitted_by=current_user.user_id,
        period_year=payload.period_year,
        period_month=payload.period_month,
        route_check_status=payload.route_check_status,
        siren_check_status=payload.siren_check_status,
        volunteer_ready_count=payload.volunteer_ready_count,
        summary_notes=payload.summary_notes,
        submitted_at=datetime.now(timezone.utc),
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return _to_report_out(report, nagari, submitter)


@router.patch(
    "/{readiness_report_id}",
    response_model=ReadinessReportOut,
    status_code=status.HTTP_200_OK,
)
async def update_readiness_report(
    readiness_report_id: int,
    payload: ReadinessReportUpdateRequest,
    current_user: AuthenticatedUser = Depends(require_permission("readiness_report", "U")),
    db: AsyncSession = Depends(get_db),
) -> ReadinessReportOut:
    """Memperbarui laporan kesiapsiagaan bulanan nagari."""
    row = (
        await db.execute(
            select(ReadinessReport, Nagari)
            .join(Nagari, ReadinessReport.nagari_id == Nagari.nagari_id)
            .where(ReadinessReport.readiness_report_id == readiness_report_id)
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Laporan kesiapsiagaan #{readiness_report_id} tidak ditemukan.",
            details={"readiness_report_id": readiness_report_id},
        )
    report, nagari = row[0], row[1]
    enforce_inventory_nagari_scope(current_user, report.nagari_id)

    fields_set = payload.model_fields_set
    if payload.route_check_status is not None:
        report.route_check_status = payload.route_check_status
    if payload.siren_check_status is not None:
        report.siren_check_status = payload.siren_check_status
    if payload.volunteer_ready_count is not None:
        report.volunteer_ready_count = payload.volunteer_ready_count
    if "summary_notes" in fields_set:
        report.summary_notes = payload.summary_notes

    report.submitted_by = current_user.user_id
    report.submitted_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(report)

    submitter = (
        await db.execute(select(User).where(User.user_id == current_user.user_id))
    ).scalar_one_or_none()
    return _to_report_out(report, nagari, submitter)
