import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import uuid4

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import AuthenticatedUser
from app.core.exceptions import SiagaDASException
from app.db.session import AsyncSessionLocal
from app.models import (
    Alert,
    AlertStation,
    AssemblyPoint,
    AuditLog,
    Das,
    EvacuationRoute,
    Nagari,
    Station,
    Telemetry,
    ThresholdVersion,
    User,
)
from app.schemas.alert import (
    AlertAssemblyPointOut,
    AlertCancelFalseAlarmRequest,
    AlertConfirmRequest,
    AlertManualCreateRequest,
    AlertOut,
    AlertRejectRequest,
    AlertStationEvidenceOut,
)
from app.services.cap_builder import build_cap_xml_payload

logger = logging.getLogger("siagadas.alert_workflow")


@dataclass(frozen=True, slots=True)
class AlertHookEvent:
    """Event integrasi internal yang dipancarkan setelah perubahan status peringatan commit."""

    event_type: Literal["ALERT_DISPATCHED", "ALERT_CANCELLED"]
    alert_id: int
    das_id: str
    nagari_id: str | None
    alert_level: str
    source_type: str
    confirmation_status: str
    triggered_at: datetime
    resolved_at: datetime | None = None


AlertHookCallback = Callable[[AlertHookEvent], Awaitable[None]]
_alert_dispatch_hooks: list[AlertHookCallback] = []


def register_alert_dispatch_hook(callback: AlertHookCallback) -> None:
    """Mendaftarkan callback integrasi (untuk BE-10 WebSocket Hub & BE-11 NotificationChannel)."""
    if callback not in _alert_dispatch_hooks:
        _alert_dispatch_hooks.append(callback)


def unregister_alert_dispatch_hook(callback: AlertHookCallback) -> None:
    """Menghapus callback integrasi (terutama untuk cleanup pengujian)."""
    if callback in _alert_dispatch_hooks:
        _alert_dispatch_hooks.remove(callback)


async def emit_alert_dispatch_event(event: AlertHookEvent) -> None:
    """Memanggil seluruh hook terdaftar tanpa menggagalkan transaksi utama."""
    for callback in list(_alert_dispatch_hooks):
        try:
            await callback(event)
        except Exception:
            logger.exception(
                "Gagal mengeksekusi alert hook %s untuk alert_id=%s.",
                event.event_type,
                event.alert_id,
            )


@dataclass(frozen=True, slots=True)
class FailsafeCheckSummary:
    """Ringkasan eksekusi background worker Auto Fail-Safe 90 detik."""

    triggered_alert_ids: list[int]


def _snapshot_alert_audit(alert: Alert) -> dict[str, Any]:
    """Membuat snapshot ringkas field status alert untuk old_value/new_value t_audit_log."""
    return {
        "alert_level": alert.alert_level,
        "source_type": alert.source_type,
        "confirmation_status": alert.confirmation_status,
        "confirmed_by": alert.confirmed_by,
        "confirmed_at": alert.confirmed_at.isoformat() if alert.confirmed_at else None,
        "is_false_alarm": alert.is_false_alarm,
        "clarification_deadline_at": (
            alert.clarification_deadline_at.isoformat()
            if alert.clarification_deadline_at
            else None
        ),
        "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
    }


def _to_hook_event(
    event_type: Literal["ALERT_DISPATCHED", "ALERT_CANCELLED"],
    alert: Alert,
) -> AlertHookEvent:
    """Membangun AlertHookEvent dari instance Alert."""
    return AlertHookEvent(
        event_type=event_type,
        alert_id=alert.alert_id,
        das_id=alert.das_id,
        nagari_id=alert.nagari_id,
        alert_level=alert.alert_level,
        source_type=alert.source_type,
        confirmation_status=alert.confirmation_status,
        triggered_at=alert.triggered_at,
        resolved_at=alert.resolved_at,
    )


async def _load_das_and_nagari_names(
    db: AsyncSession,
    das_id: str,
    nagari_id: str | None,
) -> tuple[str, str | None]:
    """Mengambil nama DAS dan nama Nagari (jika ada) untuk keperluan CAP XML & respons."""
    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == das_id))
    ).scalar_one_or_none() or das_id
    nagari_name: str | None = None
    if nagari_id is not None:
        nagari_name = (
            await db.execute(select(Nagari.nagari_name).where(Nagari.nagari_id == nagari_id))
        ).scalar_one_or_none()
    return das_name, nagari_name


async def load_alert_stations_map(
    db: AsyncSession,
    alert_ids: list[int],
) -> dict[int, list[AlertStationEvidenceOut]]:
    """Mengambil daftar bukti t_alert_station untuk sekumpulan alert_id."""
    if not alert_ids:
        return {}

    stmt = (
        select(
            AlertStation,
            Station.station_name,
            Telemetry.rainfall_mm,
            Telemetry.water_level_cm,
            Telemetry.recorded_at,
            ThresholdVersion.version_no,
        )
        .join(Station, AlertStation.station_code == Station.station_code)
        .join(Telemetry, AlertStation.telemetry_id == Telemetry.telemetry_id)
        .join(
            ThresholdVersion,
            AlertStation.threshold_version_id == ThresholdVersion.threshold_version_id,
        )
        .where(AlertStation.alert_id.in_(alert_ids))
        .order_by(AlertStation.alert_station_id.asc())
    )
    rows = (await db.execute(stmt)).all()
    grouped: dict[int, list[AlertStationEvidenceOut]] = defaultdict(list)
    for evidence, st_name, rain_mm, water_cm, rec_at, ver_no in rows:
        grouped[evidence.alert_id].append(
            AlertStationEvidenceOut(
                alert_station_id=evidence.alert_station_id,
                station_code=evidence.station_code,
                station_name=st_name,
                telemetry_id=evidence.telemetry_id,
                rainfall_mm=float(rain_mm),
                water_level_cm=float(water_cm),
                recorded_at=rec_at,
                threshold_version_id=evidence.threshold_version_id,
                threshold_version_no=ver_no,
                exceeded_metric=evidence.exceeded_metric,
            )
        )
    return grouped


async def load_assembly_points_for_alert(
    db: AsyncSession,
    *,
    das_id: str,
    nagari_id: str | None,
) -> list[AlertAssemblyPointOut]:
    """Mengambil daftar titik kumpul relevan beserta status rute TERPUTUS untuk checklist konfirmasi."""
    ap_stmt = (
        select(AssemblyPoint)
        .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
        .where(AssemblyPoint.is_active.is_(True), Nagari.das_id == das_id)
    )
    if nagari_id is not None:
        ap_stmt = ap_stmt.where(AssemblyPoint.nagari_id == nagari_id)
    ap_stmt = ap_stmt.order_by(AssemblyPoint.assembly_point_id.asc())

    points = (await db.execute(ap_stmt)).scalars().all()
    if not points:
        return []

    point_ids = [p.assembly_point_id for p in points]
    routes = (
        await db.execute(
            select(EvacuationRoute).where(
                EvacuationRoute.assembly_point_id.in_(point_ids),
                EvacuationRoute.is_active.is_(True),
            )
        )
    ).scalars().all()

    routes_by_ap: dict[int, list[str]] = defaultdict(list)
    for route in routes:
        routes_by_ap[route.assembly_point_id].append(route.condition_status)

    result: list[AlertAssemblyPointOut] = []
    for point in points:
        statuses = routes_by_ap.get(point.assembly_point_id, [])
        has_routes = len(statuses) > 0
        all_cut = has_routes and all(st == "TERPUTUS" for st in statuses)
        result.append(
            AlertAssemblyPointOut(
                assembly_point_id=point.assembly_point_id,
                nagari_id=point.nagari_id,
                point_name=point.point_name,
                capacity=point.capacity,
                has_active_route=has_routes,
                all_routes_cut=all_cut,
            )
        )
    return result


async def build_alert_out(
    db: AsyncSession,
    alert: Alert,
    *,
    include_assembly_points: bool = False,
) -> AlertOut:
    """Membangun AlertOut lengkap untuk satu objek Alert."""
    das_name, nagari_name = await _load_das_and_nagari_names(db, alert.das_id, alert.nagari_id)
    confirmed_by_name: str | None = None
    if alert.confirmed_by is not None:
        confirmed_by_name = (
            await db.execute(select(User.full_name).where(User.user_id == alert.confirmed_by))
        ).scalar_one_or_none()

    stations_map = await load_alert_stations_map(db, [alert.alert_id])
    assembly_points: list[AlertAssemblyPointOut] = []
    if include_assembly_points:
        assembly_points = await load_assembly_points_for_alert(
            db, das_id=alert.das_id, nagari_id=alert.nagari_id
        )

    return AlertOut(
        alert_id=alert.alert_id,
        das_id=alert.das_id,
        das_name=das_name,
        nagari_id=alert.nagari_id,
        nagari_name=nagari_name,
        alert_level=alert.alert_level,  # type: ignore[arg-type]
        source_type=alert.source_type,  # type: ignore[arg-type]
        confirmation_status=alert.confirmation_status,  # type: ignore[arg-type]
        validation_summary=dict(alert.validation_summary or {}),
        confirmation_deadline_at=alert.confirmation_deadline_at,
        confirmed_by=alert.confirmed_by,
        confirmed_by_name=confirmed_by_name,
        confirmed_at=alert.confirmed_at,
        cap_identifier=alert.cap_identifier,
        cap_xml_payload=alert.cap_xml_payload,
        is_false_alarm=alert.is_false_alarm,
        clarification_deadline_at=alert.clarification_deadline_at,
        clarification_sent_at=alert.clarification_sent_at,
        triggered_at=alert.triggered_at,
        resolved_at=alert.resolved_at,
        stations=stations_map.get(alert.alert_id, []),
        assembly_points=assembly_points,
    )


async def _get_alert_or_404(db: AsyncSession, alert_id: int) -> Alert:
    """Mengambil baris Alert atau melempar 404 NOT_FOUND."""
    alert = (await db.execute(select(Alert).where(Alert.alert_id == alert_id))).scalar_one_or_none()
    if alert is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Peringatan dengan ID {alert_id} tidak ditemukan.",
        )
    return alert


async def run_failsafe_check(
    db: AsyncSession,
    now: datetime | None = None,
) -> FailsafeCheckSummary:
    """Mengubah alert PENDING yang melewati batas 90 detik menjadi FAILSAFE / FAILSAFE_SENT."""
    current_time = now or datetime.now(timezone.utc)
    stmt = (
        select(Alert)
        .where(
            Alert.confirmation_status == "PENDING",
            Alert.confirmation_deadline_at.is_not(None),
            Alert.confirmation_deadline_at <= current_time,
        )
        .order_by(Alert.confirmation_deadline_at.asc(), Alert.alert_id.asc())
        .with_for_update(skip_locked=True)
    )
    expired_alerts = (await db.execute(stmt)).scalars().all()
    if not expired_alerts:
        return FailsafeCheckSummary(triggered_alert_ids=[])

    triggered_ids: list[int] = []
    hook_events: list[AlertHookEvent] = []

    for alert in expired_alerts:
        old_value = _snapshot_alert_audit(alert)
        alert.source_type = "FAILSAFE"
        alert.confirmation_status = "FAILSAFE_SENT"
        alert.confirmed_by = None
        alert.confirmed_at = current_time

        das_name, nagari_name = await _load_das_and_nagari_names(db, alert.das_id, alert.nagari_id)
        alert.cap_xml_payload = build_cap_xml_payload(
            alert=alert,
            das_name=das_name,
            nagari_name=nagari_name,
        )

        db.add(
            AuditLog(
                user_id=None,
                actor_label="SYSTEM:FAILSAFE_WORKER",
                action_type="ALERT_FAILSAFE_SENT",
                entity_name="t_alert",
                entity_id=str(alert.alert_id),
                old_value=old_value,
                new_value=_snapshot_alert_audit(alert),
                ip_address=None,
            )
        )
        triggered_ids.append(alert.alert_id)
        hook_events.append(_to_hook_event("ALERT_DISPATCHED", alert))

    await db.commit()
    for event in hook_events:
        await emit_alert_dispatch_event(event)

    return FailsafeCheckSummary(triggered_alert_ids=triggered_ids)


async def failsafe_worker_loop(interval_seconds: int | None = None) -> None:
    """Loop background worker periodik untuk mengeksekusi Auto Fail-Safe 90 detik."""
    sleep_seconds = (
        interval_seconds
        if interval_seconds is not None
        else settings.FAILSAFE_CHECK_INTERVAL_SECONDS
    )
    while True:
        try:
            async with AsyncSessionLocal() as session:
                await run_failsafe_check(session)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Gagal menjalankan background check Auto Fail-Safe 90 detik.")
        await asyncio.sleep(sleep_seconds)


async def confirm_alert(
    db: AsyncSession,
    *,
    alert_id: int,
    current_user: AuthenticatedUser,
    payload: AlertConfirmRequest | None,
    ip_address: str | None,
) -> AlertOut:
    """Mengonfirmasi peringatan PENDING -> CONFIRMED oleh Operator Pusdalops (A1)."""
    alert = await _get_alert_or_404(db, alert_id)
    if alert.confirmation_status != "PENDING":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_STATUS_TRANSITION",
            message=(
                f"Peringatan #{alert_id} berstatus '{alert.confirmation_status}' "
                "dan tidak dapat dikonfirmasi lagi."
            ),
            details={"current_status": alert.confirmation_status},
        )

    now_ts = datetime.now(timezone.utc)
    old_value = _snapshot_alert_audit(alert)

    summary = dict(alert.validation_summary or {})
    if payload is not None:
        if payload.notes is not None:
            summary["confirmation_notes"] = payload.notes
        if payload.checked_assembly_point_ids is not None:
            summary["checked_assembly_point_ids"] = payload.checked_assembly_point_ids

    alert.confirmation_status = "CONFIRMED"
    alert.confirmed_by = current_user.user_id
    alert.confirmed_at = now_ts
    alert.validation_summary = summary

    das_name, nagari_name = await _load_das_and_nagari_names(db, alert.das_id, alert.nagari_id)
    alert.cap_xml_payload = build_cap_xml_payload(
        alert=alert,
        das_name=das_name,
        nagari_name=nagari_name,
    )

    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type="ALERT_CONFIRMED",
            entity_name="t_alert",
            entity_id=str(alert.alert_id),
            old_value=old_value,
            new_value=_snapshot_alert_audit(alert),
            ip_address=ip_address,
        )
    )

    await db.commit()
    await db.refresh(alert)
    await emit_alert_dispatch_event(_to_hook_event("ALERT_DISPATCHED", alert))
    return await build_alert_out(db, alert, include_assembly_points=True)


async def reject_alert(
    db: AsyncSession,
    *,
    alert_id: int,
    current_user: AuthenticatedUser,
    payload: AlertRejectRequest | None,
    ip_address: str | None,
) -> AlertOut:
    """Menolak peringatan PENDING -> REJECTED oleh Operator Pusdalops (A1) tanpa membunyikan sirine."""
    alert = await _get_alert_or_404(db, alert_id)
    if alert.confirmation_status != "PENDING":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_STATUS_TRANSITION",
            message=(
                f"Peringatan #{alert_id} berstatus '{alert.confirmation_status}' "
                "dan tidak dapat ditolak."
            ),
            details={"current_status": alert.confirmation_status},
        )

    now_ts = datetime.now(timezone.utc)
    old_value = _snapshot_alert_audit(alert)

    summary = dict(alert.validation_summary or {})
    if payload is not None and payload.reason is not None:
        summary["rejection_reason"] = payload.reason

    alert.confirmation_status = "REJECTED"
    alert.confirmed_by = current_user.user_id
    alert.confirmed_at = now_ts
    alert.resolved_at = now_ts
    alert.validation_summary = summary

    new_audit = _snapshot_alert_audit(alert)
    if payload is not None and payload.reason is not None:
        new_audit["rejection_reason"] = payload.reason

    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type="ALERT_REJECTED",
            entity_name="t_alert",
            entity_id=str(alert.alert_id),
            old_value=old_value,
            new_value=new_audit,
            ip_address=ip_address,
        )
    )

    await db.commit()
    await db.refresh(alert)
    return await build_alert_out(db, alert, include_assembly_points=True)


async def create_manual_alert(
    db: AsyncSession,
    *,
    current_user: AuthenticatedUser,
    payload: AlertManualCreateRequest,
    ip_address: str | None,
) -> AlertOut:
    """Memicu peringatan manual (MANUAL / CONFIRMED) oleh Operator Pusdalops (A1)."""
    das = (
        await db.execute(select(Das).where(Das.das_id == payload.das_id, Das.is_active.is_(True)))
    ).scalar_one_or_none()
    if das is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"DAS '{payload.das_id}' tidak ditemukan atau tidak aktif.",
        )

    nagari_name: str | None = None
    if payload.nagari_id is not None:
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
        if nagari.das_id != das.das_id:
            raise SiagaDASException(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="VALIDATION_ERROR",
                message=(
                    f"Nagari '{payload.nagari_id}' tidak termasuk dalam wilayah DAS '{das.das_id}'."
                ),
            )
        nagari_name = nagari.nagari_name

    now_ts = datetime.now(timezone.utc)
    cap_identifier = f"urn:siagadas:manual:{das.das_id}:{uuid4().hex[:12]}"
    summary: dict[str, Any] = {
        "manual_reason": payload.reason,
        "message": payload.message or payload.reason,
        "triggered_by_username": current_user.username,
    }

    alert = Alert(
        das_id=das.das_id,
        nagari_id=payload.nagari_id,
        alert_level=payload.alert_level,
        source_type="MANUAL",
        confirmation_status="CONFIRMED",
        validation_summary=summary,
        confirmation_deadline_at=None,
        confirmed_by=current_user.user_id,
        confirmed_at=now_ts,
        cap_identifier=cap_identifier,
        triggered_at=now_ts,
    )
    alert.cap_xml_payload = build_cap_xml_payload(
        alert=alert,
        das_name=das.das_name,
        nagari_name=nagari_name,
        description_override=summary["message"],
    )

    db.add(alert)
    await db.flush()

    new_audit = _snapshot_alert_audit(alert)
    new_audit["manual_reason"] = payload.reason
    new_audit["das_id"] = alert.das_id
    new_audit["nagari_id"] = alert.nagari_id

    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type="ALERT_MANUAL_TRIGGERED",
            entity_name="t_alert",
            entity_id=str(alert.alert_id),
            old_value=None,
            new_value=new_audit,
            ip_address=ip_address,
        )
    )

    await db.commit()
    await db.refresh(alert)
    await emit_alert_dispatch_event(_to_hook_event("ALERT_DISPATCHED", alert))
    return await build_alert_out(db, alert, include_assembly_points=True)


async def cancel_false_alarm(
    db: AsyncSession,
    *,
    alert_id: int,
    current_user: AuthenticatedUser,
    payload: AlertCancelFalseAlarmRequest,
    ip_address: str | None,
) -> AlertOut:
    """Membatalkan peringatan CONFIRMED/FAILSAFE_SENT menjadi CANCELLED_FALSE_ALARM (+48 jam)."""
    alert = await _get_alert_or_404(db, alert_id)
    if alert.confirmation_status not in {"CONFIRMED", "FAILSAFE_SENT"}:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_STATUS_TRANSITION",
            message=(
                f"Peringatan #{alert_id} berstatus '{alert.confirmation_status}'. "
                "Hanya peringatan CONFIRMED atau FAILSAFE_SENT yang dapat ditandai sebagai alarm palsu."
            ),
            details={"current_status": alert.confirmation_status},
        )

    now_ts = datetime.now(timezone.utc)
    old_value = _snapshot_alert_audit(alert)

    summary = dict(alert.validation_summary or {})
    summary["false_alarm_reason"] = payload.reason
    summary["cancelled_by_username"] = current_user.username

    alert.confirmation_status = "CANCELLED_FALSE_ALARM"
    alert.is_false_alarm = True
    alert.clarification_deadline_at = now_ts + timedelta(
        hours=settings.FALSE_ALARM_CLARIFICATION_HOURS
    )
    alert.resolved_at = now_ts
    alert.validation_summary = summary

    das_name, nagari_name = await _load_das_and_nagari_names(db, alert.das_id, alert.nagari_id)
    alert.cap_xml_payload = build_cap_xml_payload(
        alert=alert,
        das_name=das_name,
        nagari_name=nagari_name,
        description_override=payload.reason,
    )

    new_audit = _snapshot_alert_audit(alert)
    new_audit["false_alarm_reason"] = payload.reason

    db.add(
        AuditLog(
            user_id=current_user.user_id,
            actor_label=f"{current_user.role_code}:{current_user.username}",
            action_type="ALERT_CANCELLED_FALSE_ALARM",
            entity_name="t_alert",
            entity_id=str(alert.alert_id),
            old_value=old_value,
            new_value=new_audit,
            ip_address=ip_address,
        )
    )

    await db.commit()
    await db.refresh(alert)
    await emit_alert_dispatch_event(_to_hook_event("ALERT_CANCELLED", alert))
    return await build_alert_out(db, alert, include_assembly_points=True)
