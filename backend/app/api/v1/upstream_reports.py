from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Body, Depends, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.deps import AuthenticatedUser, enforce_nagari_scope, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import AuditLog, Nagari, UpstreamReport, User
from app.schemas.upstream_report import (
    UpstreamCategory,
    UpstreamReportCreateRequest,
    UpstreamReportDecisionRequest,
    UpstreamReportListResponse,
    UpstreamReportOut,
    UpstreamValidationStatus,
)

router = APIRouter(prefix="/upstream-reports", tags=["Laporan Kondisi Hulu"])


def _to_upstream_report_out(
    report: UpstreamReport,
    nagari: Nagari,
    reporter_name: str,
    verifier_name: str | None,
    *,
    is_duplicate: bool = False,
) -> UpstreamReportOut:
    """Mengonversi model UpstreamReport beserta relasinya menjadi schema respons."""
    return UpstreamReportOut(
        upstream_report_id=report.upstream_report_id,
        client_report_id=report.client_report_id,
        nagari_id=report.nagari_id,
        nagari_name=nagari.nagari_name,
        das_id=nagari.das_id,
        reporter_id=report.reporter_id,
        reporter_name=reporter_name,
        category=report.category,  # type: ignore[arg-type]
        description=report.description,
        photo_path=report.photo_path,
        latitude=float(report.latitude) if report.latitude is not None else None,
        longitude=float(report.longitude) if report.longitude is not None else None,
        validation_status=report.validation_status,  # type: ignore[arg-type]
        verified_by=report.verified_by,
        verifier_name=verifier_name,
        reported_at=report.reported_at,
        synced_at=report.synced_at,
        is_duplicate=is_duplicate,
    )


async def _fetch_report_row(
    db: AsyncSession,
    *,
    upstream_report_id: int | None = None,
    client_report_id: str | None = None,
) -> tuple[UpstreamReport, Nagari, str, str | None] | None:
    """Mengambil satu laporan hulu beserta nagari, nama pelapor, dan nama verifikator."""
    reporter_user = aliased(User)
    verifier_user = aliased(User)

    stmt = (
        select(UpstreamReport, Nagari, reporter_user.full_name, verifier_user.full_name)
        .join(Nagari, UpstreamReport.nagari_id == Nagari.nagari_id)
        .join(reporter_user, UpstreamReport.reporter_id == reporter_user.user_id)
        .outerjoin(verifier_user, UpstreamReport.verified_by == verifier_user.user_id)
    )
    if upstream_report_id is not None:
        stmt = stmt.where(UpstreamReport.upstream_report_id == upstream_report_id)
    elif client_report_id is not None:
        stmt = stmt.where(UpstreamReport.client_report_id == client_report_id)
    else:
        return None

    row = (await db.execute(stmt)).first()
    if row is None:
        return None
    return row[0], row[1], row[2], row[3]


async def _apply_verification_decision(
    *,
    upstream_report_id: int,
    target_status: Literal["VERIFIED", "REJECTED"],
    payload: UpstreamReportDecisionRequest | None,
    request: Request,
    current_user: AuthenticatedUser,
    db: AsyncSession,
) -> UpstreamReportOut:
    """Menjalankan transisi PENDING -> VERIFIED/REJECTED dan mencatat audit log."""
    row = await _fetch_report_row(db, upstream_report_id=upstream_report_id)
    if row is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Laporan kondisi hulu dengan ID {upstream_report_id} tidak ditemukan.",
        )

    report, nagari, reporter_name, _verifier_name = row
    if report.validation_status != "PENDING":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_STATUS_TRANSITION",
            message=(
                f"Laporan hulu #{upstream_report_id} sudah berstatus '{report.validation_status}' "
                "dan tidak dapat diproses ulang."
            ),
            details={"current_status": report.validation_status},
        )

    old_value = {
        "validation_status": report.validation_status,
        "verified_by": report.verified_by,
    }
    report.validation_status = target_status
    report.verified_by = current_user.user_id

    new_value: dict[str, object] = {
        "validation_status": target_status,
        "verified_by": current_user.user_id,
    }
    if payload is not None and payload.reason is not None:
        new_value["reason"] = payload.reason

    action_type = (
        "UPSTREAM_REPORT_VERIFIED" if target_status == "VERIFIED" else "UPSTREAM_REPORT_REJECTED"
    )
    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type=action_type,
            entity_name="t_upstream_report",
            entity_id=str(report.upstream_report_id),
            old_value=old_value,
            new_value=new_value,
            ip_address=request.client.host if request.client else None,
        )
    )

    await db.commit()
    await db.refresh(report)

    return _to_upstream_report_out(
        report=report,
        nagari=nagari,
        reporter_name=reporter_name,
        verifier_name=current_user.full_name,
        is_duplicate=False,
    )


@router.post("", response_model=UpstreamReportOut, status_code=status.HTTP_201_CREATED)
async def create_upstream_report(
    payload: UpstreamReportCreateRequest,
    response: Response,
    current_user: AuthenticatedUser = Depends(require_permission("upstream_report", "C")),
    db: AsyncSession = Depends(get_db),
) -> UpstreamReportOut:
    """Mengirim laporan kondisi hulu secara idempoten berdasarkan client_report_id."""
    nagari = (
        await db.execute(
            select(Nagari).where(
                Nagari.nagari_id == payload.nagari_id,
                Nagari.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if nagari is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Nagari '{payload.nagari_id}' tidak ditemukan atau tidak aktif.",
        )

    if current_user.das_id is not None and nagari.das_id != current_user.das_id:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="Akses ditolak: relawan hanya dapat mengirim laporan untuk nagari di dalam DAS miliknya.",
            details={"user_das_id": current_user.das_id, "target_das_id": nagari.das_id},
        )

    synced_at = datetime.now(timezone.utc)
    insert_stmt = (
        pg_insert(UpstreamReport)
        .values(
            client_report_id=payload.client_report_id,
            nagari_id=nagari.nagari_id,
            reporter_id=current_user.user_id,
            category=payload.category,
            description=payload.description,
            photo_path=payload.photo_path,
            latitude=payload.latitude,
            longitude=payload.longitude,
            validation_status="PENDING",
            verified_by=None,
            reported_at=payload.reported_at,
            synced_at=synced_at,
        )
        .on_conflict_do_nothing(index_elements=["client_report_id"])
        .returning(UpstreamReport.upstream_report_id)
    )
    inserted_id = (await db.execute(insert_stmt)).scalar_one_or_none()

    if inserted_id is None:
        await db.rollback()
        existing_row = await _fetch_report_row(db, client_report_id=payload.client_report_id)
        if existing_row is None:
            raise SiagaDASException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                code="INTERNAL_ERROR",
                message="Gagal mengambil data laporan hulu idempoten.",
            )

        existing_report, existing_nagari, existing_reporter_name, existing_verifier_name = existing_row
        if existing_report.reporter_id != current_user.user_id:
            raise SiagaDASException(
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_RECORD",
                message=f"client_report_id '{payload.client_report_id}' sudah digunakan oleh pelapor lain.",
            )

        response.status_code = status.HTTP_200_OK
        return _to_upstream_report_out(
            report=existing_report,
            nagari=existing_nagari,
            reporter_name=existing_reporter_name,
            verifier_name=existing_verifier_name,
            is_duplicate=True,
        )

    await db.commit()
    created_row = await _fetch_report_row(db, upstream_report_id=inserted_id)
    assert created_row is not None
    report, report_nagari, reporter_name, verifier_name = created_row
    return _to_upstream_report_out(
        report=report,
        nagari=report_nagari,
        reporter_name=reporter_name,
        verifier_name=verifier_name,
        is_duplicate=False,
    )


@router.get("", response_model=UpstreamReportListResponse, status_code=status.HTTP_200_OK)
async def list_upstream_reports(
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    validation_status: UpstreamValidationStatus | None = Query(default=None),
    category: UpstreamCategory | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("upstream_report", "R")),
    db: AsyncSession = Depends(get_db),
) -> UpstreamReportListResponse:
    """Mengambil daftar laporan kondisi hulu sesuai cakupan RBAC pengguna."""
    filters = []

    if current_user.role_code == "A4":
        filters.append(UpstreamReport.reporter_id == current_user.user_id)
    elif current_user.role_code == "A3":
        if nagari_id is not None:
            enforce_nagari_scope(current_user, nagari_id)
        if current_user.nagari_id is None:
            return UpstreamReportListResponse(total=0, items=[])
        filters.append(UpstreamReport.nagari_id == current_user.nagari_id)

    if das_id:
        filters.append(Nagari.das_id == das_id)
    if nagari_id and current_user.role_code != "A3":
        filters.append(UpstreamReport.nagari_id == nagari_id)
    if validation_status:
        filters.append(UpstreamReport.validation_status == validation_status)
    if category:
        filters.append(UpstreamReport.category == category)

    count_stmt = select(func.count(UpstreamReport.upstream_report_id)).join(
        Nagari, UpstreamReport.nagari_id == Nagari.nagari_id
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    reporter_user = aliased(User)
    verifier_user = aliased(User)
    stmt = (
        select(UpstreamReport, Nagari, reporter_user.full_name, verifier_user.full_name)
        .join(Nagari, UpstreamReport.nagari_id == Nagari.nagari_id)
        .join(reporter_user, UpstreamReport.reporter_id == reporter_user.user_id)
        .outerjoin(verifier_user, UpstreamReport.verified_by == verifier_user.user_id)
        .order_by(UpstreamReport.reported_at.desc(), UpstreamReport.upstream_report_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    return UpstreamReportListResponse(
        total=total,
        items=[
            _to_upstream_report_out(
                report=row[0],
                nagari=row[1],
                reporter_name=row[2],
                verifier_name=row[3],
                is_duplicate=False,
            )
            for row in rows
        ],
    )


@router.post(
    "/{upstream_report_id}/verify",
    response_model=UpstreamReportOut,
    status_code=status.HTTP_200_OK,
)
async def verify_upstream_report(
    upstream_report_id: int,
    request: Request,
    payload: UpstreamReportDecisionRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("upstream_report", "E")),
    db: AsyncSession = Depends(get_db),
) -> UpstreamReportOut:
    """Memverifikasi laporan kondisi hulu (PENDING -> VERIFIED) oleh Operator Pusdalops A1."""
    return await _apply_verification_decision(
        upstream_report_id=upstream_report_id,
        target_status="VERIFIED",
        payload=payload,
        request=request,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/{upstream_report_id}/reject",
    response_model=UpstreamReportOut,
    status_code=status.HTTP_200_OK,
)
async def reject_upstream_report(
    upstream_report_id: int,
    request: Request,
    payload: UpstreamReportDecisionRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("upstream_report", "E")),
    db: AsyncSession = Depends(get_db),
) -> UpstreamReportOut:
    """Menolak laporan kondisi hulu (PENDING -> REJECTED) oleh Operator Pusdalops A1."""
    return await _apply_verification_decision(
        upstream_report_id=upstream_report_id,
        target_status="REJECTED",
        payload=payload,
        request=request,
        current_user=current_user,
        db=db,
    )
