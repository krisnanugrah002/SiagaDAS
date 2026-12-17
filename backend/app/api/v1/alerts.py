from fastapi import APIRouter, Body, Depends, Query, Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.deps import AuthenticatedUser, enforce_nagari_scope, require_permission
from app.db.session import get_db
from app.models import Alert, Das, Nagari, User
from app.schemas.alert import (
    AlertCancelFalseAlarmRequest,
    AlertConfirmRequest,
    AlertConfirmationStatus,
    AlertLevel,
    AlertListResponse,
    AlertManualCreateRequest,
    AlertOut,
    AlertRejectRequest,
    AlertSourceType,
)
from app.services.alert_workflow import (
    _get_alert_or_404,
    build_alert_out,
    cancel_false_alarm,
    confirm_alert,
    create_manual_alert,
    load_alert_stations_map,
    reject_alert,
)

router = APIRouter(prefix="/alerts", tags=["Peringatan & Validasi"])


def _client_ip(request: Request) -> str | None:
    """Mengambil IP client jika tersedia pada request."""
    return request.client.host if request.client else None


@router.get("", response_model=AlertListResponse, status_code=status.HTTP_200_OK)
async def list_alerts(
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    alert_level: AlertLevel | None = Query(default=None),
    source_type: AlertSourceType | None = Query(default=None),
    confirmation_status: AlertConfirmationStatus | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(require_permission("alert", "R")),
    db: AsyncSession = Depends(get_db),
) -> AlertListResponse:
    """Mengambil daftar peringatan dini beserta bukti stasiun (t_alert_station) dan payload CAP."""
    filters = []

    if current_user.role_code == "A3":
        if nagari_id is not None:
            enforce_nagari_scope(current_user, nagari_id)
        if current_user.nagari_id is None:
            return AlertListResponse(total=0, items=[])
        filters.append(
            or_(
                Alert.nagari_id == current_user.nagari_id,
                and_(Alert.nagari_id.is_(None), Alert.das_id == current_user.das_id),
            )
        )

    if das_id:
        filters.append(Alert.das_id == das_id)
    if nagari_id and current_user.role_code != "A3":
        filters.append(Alert.nagari_id == nagari_id)
    if alert_level:
        filters.append(Alert.alert_level == alert_level)
    if source_type:
        filters.append(Alert.source_type == source_type)
    if confirmation_status:
        filters.append(Alert.confirmation_status == confirmation_status)
    if active_only:
        filters.append(Alert.resolved_at.is_(None))
        filters.append(
            Alert.confirmation_status.in_(["AUTO_SENT", "PENDING", "CONFIRMED", "FAILSAFE_SENT"])
        )

    count_stmt = select(func.count(Alert.alert_id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    confirmer_user = aliased(User)
    stmt = (
        select(Alert, Das.das_name, Nagari.nagari_name, confirmer_user.full_name)
        .join(Das, Alert.das_id == Das.das_id)
        .outerjoin(Nagari, Alert.nagari_id == Nagari.nagari_id)
        .outerjoin(confirmer_user, Alert.confirmed_by == confirmer_user.user_id)
        .order_by(Alert.triggered_at.desc(), Alert.alert_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    alert_ids = [row[0].alert_id for row in rows]
    stations_map = await load_alert_stations_map(db, alert_ids)

    items = [
        AlertOut(
            alert_id=alert.alert_id,
            das_id=alert.das_id,
            das_name=d_name,
            nagari_id=alert.nagari_id,
            nagari_name=n_name,
            alert_level=alert.alert_level,  # type: ignore[arg-type]
            source_type=alert.source_type,  # type: ignore[arg-type]
            confirmation_status=alert.confirmation_status,  # type: ignore[arg-type]
            validation_summary=dict(alert.validation_summary or {}),
            confirmation_deadline_at=alert.confirmation_deadline_at,
            confirmed_by=alert.confirmed_by,
            confirmed_by_name=conf_name,
            confirmed_at=alert.confirmed_at,
            cap_identifier=alert.cap_identifier,
            cap_xml_payload=alert.cap_xml_payload,
            is_false_alarm=alert.is_false_alarm,
            clarification_deadline_at=alert.clarification_deadline_at,
            clarification_sent_at=alert.clarification_sent_at,
            triggered_at=alert.triggered_at,
            resolved_at=alert.resolved_at,
            stations=stations_map.get(alert.alert_id, []),
            assembly_points=[],
        )
        for alert, d_name, n_name, conf_name in rows
    ]
    return AlertListResponse(total=total, items=items)


@router.get("/{alert_id}", response_model=AlertOut, status_code=status.HTTP_200_OK)
async def get_alert_detail(
    alert_id: int,
    current_user: AuthenticatedUser = Depends(require_permission("alert", "R")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    """Mengambil detail peringatan beserta bukti stasiun, CAP XML, dan checklist titik kumpul."""
    alert = await _get_alert_or_404(db, alert_id)
    if current_user.role_code == "A3":
        if alert.nagari_id is not None:
            enforce_nagari_scope(current_user, alert.nagari_id)
        elif alert.das_id != current_user.das_id:
            enforce_nagari_scope(current_user, "__CROSS_DAS__")
    return await build_alert_out(db, alert, include_assembly_points=True)


@router.post("/manual", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
async def trigger_manual_alert(
    payload: AlertManualCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    """Memicu peringatan manual oleh Operator Pusdalops BPBD (A1)."""
    return await create_manual_alert(
        db,
        current_user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.post("/{alert_id}/confirm", response_model=AlertOut, status_code=status.HTTP_200_OK)
async def confirm_pending_alert(
    alert_id: int,
    request: Request,
    payload: AlertConfirmRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    """Mengonfirmasi peringatan PENDING menjadi CONFIRMED dan menghasilkan CAP XML."""
    return await confirm_alert(
        db,
        alert_id=alert_id,
        current_user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.post("/{alert_id}/reject", response_model=AlertOut, status_code=status.HTTP_200_OK)
async def reject_pending_alert(
    alert_id: int,
    request: Request,
    payload: AlertRejectRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    """Menolak peringatan PENDING menjadi REJECTED tanpa menyebarkan alarm."""
    return await reject_alert(
        db,
        alert_id=alert_id,
        current_user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.post(
    "/{alert_id}/cancel-false-alarm",
    response_model=AlertOut,
    status_code=status.HTTP_200_OK,
)
async def cancel_alert_false_alarm(
    alert_id: int,
    payload: AlertCancelFalseAlarmRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    """Menandai peringatan CONFIRMED/FAILSAFE_SENT sebagai alarm palsu (+48 jam klarifikasi)."""
    return await cancel_false_alarm(
        db,
        alert_id=alert_id,
        current_user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )
