from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Das, Nagari
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_summary import (
    build_dashboard_summary,
    resolve_dashboard_date_range,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard Risiko & KPI"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    status_code=status.HTTP_200_OK,
)
async def get_dashboard_summary(
    das_id: str | None = Query(default=None),
    date_from: str | None = Query(
        default=None,
        description="Batas awal waktu (ISO-8601 atau YYYY-MM-DD). Default 30 hari terakhir.",
    ),
    date_to: str | None = Query(
        default=None,
        description="Batas akhir waktu (ISO-8601 atau YYYY-MM-DD). Default waktu saat ini.",
    ),
    current_user: AuthenticatedUser = Depends(require_permission("dashboard", "R")),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummaryResponse:
    """Mengambil ringkasan KPI, status 3 DAS, statistik pengiriman kanal, dan tren peringatan."""
    cleaned_das_id = das_id.strip() if das_id and das_id.strip() else None
    scoped_nagari_id: str | None = None

    if current_user.role_code == "A3":
        if not current_user.nagari_id:
            raise SiagaDASException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="SCOPE_FORBIDDEN",
                message="Akun Perangkat Nagari tidak memiliki cakupan nagari_id.",
            )
        scoped_nagari_id = current_user.nagari_id
        user_das_id = current_user.das_id
        if not user_das_id:
            nagari = await db.get(Nagari, scoped_nagari_id)
            user_das_id = nagari.das_id if nagari else None

        if cleaned_das_id and user_das_id and cleaned_das_id != user_das_id:
            raise SiagaDASException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="SCOPE_FORBIDDEN",
                message=f"Akses lintas wilayah ditolak untuk DAS '{cleaned_das_id}'.",
            )
        cleaned_das_id = cleaned_das_id or user_das_id

    if cleaned_das_id is not None:
        das_obj = await db.get(Das, cleaned_das_id)
        if das_obj is None:
            raise SiagaDASException(
                status_code=status.HTTP_404_NOT_FOUND,
                code="NOT_FOUND",
                message=f"DAS '{cleaned_das_id}' tidak ditemukan.",
            )

    resolved_from, resolved_to = resolve_dashboard_date_range(date_from, date_to)
    return await build_dashboard_summary(
        db,
        das_id=cleaned_das_id,
        nagari_id=scoped_nagari_id,
        date_from=resolved_from,
        date_to=resolved_to,
    )
