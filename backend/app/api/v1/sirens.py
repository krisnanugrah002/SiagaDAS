from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Body, Depends, Query, WebSocket, WebSocketDisconnect, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import bearer_scheme, get_current_user
from app.core.exceptions import SiagaDASException
from app.core.security import hash_token
from app.db.session import AsyncSessionLocal, get_db
from app.models import Alert, AlertDelivery, AssemblyPoint, Nagari, Siren
from app.schemas.siren import (
    DasActiveAlertsResponse,
    DasSirensListResponse,
    SirenAckRequest,
    SirenAckResponse,
    SirenAlertPayloadOut,
    SirenAssemblyPointSummary,
    SirenGridItemOut,
    SirenHeartbeatRequest,
    SirenHeartbeatResponse,
)
from app.services.siren_hub import (
    SIREN_DISPATCH_ALLOWED_LEVELS,
    SIREN_DISPATCH_ALLOWED_STATUSES,
    apply_heartbeat_for_sirens,
    build_siren_alert_payload,
    ensure_siren_hook_registered,
    record_siren_ack,
    resolve_das,
    resolve_target_sirens_for_alert,
    siren_ws_hub,
    verify_siren_hub_or_device_token,
)

das_sirens_router = APIRouter(prefix="/das", tags=["Sirine & WebSocket Hub"])
sirens_rest_router = APIRouter(prefix="/sirens", tags=["Sirine & WebSocket Hub"])
sirens_ws_router = APIRouter(tags=["Sirine & WebSocket Hub"])

ensure_siren_hook_registered()


async def _optional_siren_or_user_reader(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Auth opsional untuk GET sirine: mengizinkan tanpa token, SIREN_HUB_TOKEN, token sirine, atau JWT aktor."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Format header Authorization tidak valid.",
        )

    is_siren_tok = await verify_siren_hub_or_device_token(db, raw_token=credentials.credentials)
    if is_siren_tok:
        return None

    await get_current_user(credentials=credentials, db=db)
    return None


async def _require_siren_rest_token(
    siren_id: str,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Siren:
    """Memvalidasi Bearer token (SIREN_HUB_TOKEN atau token sirine) dan mengembalikan Siren."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise SiagaDASException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
            message="Token sirine tidak ditemukan.",
        )

    raw_token = credentials.credentials.strip()
    siren = (
        await db.execute(select(Siren).where(Siren.siren_id == siren_id, Siren.is_active.is_(True)))
    ).scalar_one_or_none()
    if siren is None:
        # Periksa apakah token valid secara umum sebelum mengembalikan 404 agar token salah tetap 401
        is_valid_any = await verify_siren_hub_or_device_token(db, raw_token=raw_token)
        if not is_valid_any:
            raise SiagaDASException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="UNAUTHORIZED",
                message="Token sirine tidak valid.",
            )
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Sirine '{siren_id}' tidak ditemukan.",
        )

    if raw_token == settings.SIREN_HUB_TOKEN:
        return siren

    token_hash = hash_token(raw_token)
    if siren.siren_token_hash == token_hash:
        return siren

    other_siren = (
        await db.execute(
            select(Siren).where(Siren.is_active.is_(True), Siren.siren_token_hash == token_hash)
        )
    ).scalar_one_or_none()
    if other_siren is not None:
        raise SiagaDASException(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message=f"Token sirine milik '{other_siren.siren_id}' tidak cocok untuk '{siren_id}'.",
        )

    raise SiagaDASException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        code="UNAUTHORIZED",
        message="Token sirine tidak valid.",
    )


async def _get_unacked_active_alerts_for_das(
    db: AsyncSession,
    das_id: str,
) -> list[tuple[Alert, list[tuple[Siren, Nagari]], list[str]]]:
    """Mengambil alert SIAGA/AWAS aktif (CONFIRMED/FAILSAFE_SENT) beserta sirene yang belum ACKED."""
    alerts = (
        await db.execute(
            select(Alert)
            .where(
                Alert.das_id == das_id,
                Alert.resolved_at.is_(None),
                Alert.is_false_alarm.is_(False),
                Alert.alert_level.in_(sorted(SIREN_DISPATCH_ALLOWED_LEVELS)),
                Alert.confirmation_status.in_(sorted(SIREN_DISPATCH_ALLOWED_STATUSES)),
            )
            .order_by(Alert.triggered_at.desc(), Alert.alert_id.desc())
        )
    ).scalars().all()

    if not alerts:
        return []

    alert_ids = [a.alert_id for a in alerts]
    acked_rows = (
        await db.execute(
            select(AlertDelivery.alert_id, AlertDelivery.siren_id).where(
                AlertDelivery.alert_id.in_(alert_ids),
                AlertDelivery.channel == "SIREN",
                AlertDelivery.delivery_status == "ACKED",
                AlertDelivery.siren_id.is_not(None),
            )
        )
    ).all()

    acked_by_alert: dict[int, set[str]] = defaultdict(set)
    for a_id, s_id in acked_rows:
        if s_id:
            acked_by_alert[a_id].add(s_id)

    results: list[tuple[Alert, list[tuple[Siren, Nagari]], list[str]]] = []
    for alert in alerts:
        pairs = await resolve_target_sirens_for_alert(db, alert)
        acked_set = acked_by_alert.get(alert.alert_id, set())
        pending_siren_ids = [s.siren_id for s, _n in pairs if s.siren_id not in acked_set]
        if pending_siren_ids:
            results.append((alert, pairs, pending_siren_ids))
    return results


@das_sirens_router.get(
    "/{das_id}/sirens",
    response_model=DasSirensListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_das_sirens(
    das_id: str,
    _reader: None = Depends(_optional_siren_or_user_reader),
    db: AsyncSession = Depends(get_db),
) -> DasSirensListResponse:
    """Mengambil daftar sirine per DAS untuk inisialisasi grid /das1-/das3."""
    das = await resolve_das(db, das_id)

    siren_rows = (
        await db.execute(
            select(Siren, Nagari)
            .join(Nagari, Siren.nagari_id == Nagari.nagari_id)
            .where(Siren.is_active.is_(True), Nagari.das_id == das.das_id)
            .order_by(Siren.siren_id.asc())
        )
    ).all()

    nagari_ids = sorted({nag.nagari_id for _s, nag in siren_rows})
    ap_by_nagari: dict[str, list[SirenAssemblyPointSummary]] = defaultdict(list)
    if nagari_ids:
        ap_rows = (
            await db.execute(
                select(AssemblyPoint)
                .where(
                    AssemblyPoint.is_active.is_(True),
                    AssemblyPoint.nagari_id.in_(nagari_ids),
                )
                .order_by(AssemblyPoint.assembly_point_id.asc())
            )
        ).scalars().all()
        for ap in ap_rows:
            ap_by_nagari[ap.nagari_id].append(
                SirenAssemblyPointSummary(
                    assembly_point_id=ap.assembly_point_id,
                    point_name=ap.point_name,
                    latitude=float(ap.latitude),
                    longitude=float(ap.longitude),
                )
            )

    active_entries = await _get_unacked_active_alerts_for_das(db, das.das_id)
    active_payload_by_siren: dict[str, SirenAlertPayloadOut] = {}
    for alert, pairs, pending_siren_ids in active_entries:
        payload = await build_siren_alert_payload(
            db,
            alert,
            target_siren_pairs=pairs,
            override_siren_ids=pending_siren_ids,
        )
        for s_id in pending_siren_ids:
            active_payload_by_siren.setdefault(s_id, payload)

    sirens_out = [
        SirenGridItemOut(
            siren_id=siren.siren_id,
            nagari_id=nagari.nagari_id,
            nagari_slug=nagari.slug,
            nagari_name=nagari.nagari_name,
            siren_name=siren.siren_name,
            siren_type=siren.siren_type,
            online_status=siren.online_status,
            power_source=siren.power_source,
            last_heartbeat_at=siren.last_heartbeat_at,
            active_alert=active_payload_by_siren.get(siren.siren_id),
            assembly_points=ap_by_nagari.get(nagari.nagari_id, []),
        )
        for siren, nagari in siren_rows
    ]

    return DasSirensListResponse(
        das_id=das.das_id,
        das_name=das.das_name,
        sirens=sirens_out,
    )


@das_sirens_router.get(
    "/{das_id}/sirens/active-alerts",
    response_model=DasActiveAlertsResponse,
    status_code=status.HTTP_200_OK,
)
async def list_das_active_siren_alerts(
    das_id: str,
    _reader: None = Depends(_optional_siren_or_user_reader),
    db: AsyncSession = Depends(get_db),
) -> DasActiveAlertsResponse:
    """Fallback polling REST untuk mengambil daftar ALERT aktif yang belum di-ACK."""
    das = await resolve_das(db, das_id)
    active_entries = await _get_unacked_active_alerts_for_das(db, das.das_id)

    alerts_out: list[SirenAlertPayloadOut] = []
    for alert, pairs, pending_siren_ids in active_entries:
        alerts_out.append(
            await build_siren_alert_payload(
                db,
                alert,
                target_siren_pairs=pairs,
                override_siren_ids=pending_siren_ids,
            )
        )

    return DasActiveAlertsResponse(
        das_id=das.das_id,
        das_name=das.das_name,
        alerts=alerts_out,
    )


@sirens_rest_router.post(
    "/{siren_id}/heartbeat",
    response_model=SirenHeartbeatResponse,
    status_code=status.HTTP_200_OK,
)
async def siren_heartbeat_rest(
    siren_id: str,
    payload: SirenHeartbeatRequest | None = Body(default=None),
    siren: Siren = Depends(_require_siren_rest_token),
    db: AsyncSession = Depends(get_db),
) -> SirenHeartbeatResponse:
    """Cadangan REST untuk memperbarui status ONLINE dan last_heartbeat_at satu sirine."""
    hb_time = payload.sent_at if payload and payload.sent_at else datetime.now(timezone.utc)
    if siren.online_status != "MAINTENANCE":
        siren.online_status = "ONLINE"
    siren.last_heartbeat_at = hb_time
    await db.commit()
    await db.refresh(siren)
    return SirenHeartbeatResponse(
        siren_id=siren.siren_id,
        online_status=siren.online_status,
        last_heartbeat_at=siren.last_heartbeat_at or hb_time,
    )


@sirens_rest_router.post(
    "/{siren_id}/ack",
    response_model=SirenAckResponse,
    status_code=status.HTTP_200_OK,
)
async def siren_ack_rest(
    siren_id: str,
    payload: SirenAckRequest,
    _siren: Siren = Depends(_require_siren_rest_token),
    db: AsyncSession = Depends(get_db),
) -> SirenAckResponse:
    """Cadangan REST untuk mencatat ACK ('Diterima/Matikan') ke t_alert_delivery."""
    delivery = await record_siren_ack(
        db,
        alert_id=payload.alert_id,
        siren_id=siren_id,
        acked_by=payload.acked_by,
        acked_at=payload.acked_at,
    )
    return SirenAckResponse(
        alert_id=delivery.alert_id,
        siren_id=siren_id,
        acked_by=payload.acked_by,
        delivered_or_acked_at=delivery.delivered_or_acked_at or datetime.now(timezone.utc),
    )


def _extract_ws_token(websocket: WebSocket, token_query: str | None) -> str | None:
    """Mengambil token WS dari query param ?token=... atau header Authorization Bearer."""
    if token_query and token_query.strip():
        return token_query.strip()
    auth_header = websocket.headers.get("authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        candidate = auth_header[7:].strip()
        return candidate or None
    return None


def _parse_iso_datetime(raw_value: Any) -> datetime | None:
    """Mem-parsing timestamp ISO-8601 opsional dari pesan WebSocket."""
    if not raw_value or not isinstance(raw_value, str):
        return None
    normalized = raw_value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


@sirens_ws_router.websocket("/sirens/das/{das_id}")
async def siren_das_websocket(
    websocket: WebSocket,
    das_id: str,
    token: str | None = Query(default=None),
) -> None:
    """Endpoint WebSocket Hub Sirine real-time per DAS (/ws/v1/sirens/das/{das_id})."""
    raw_token = _extract_ws_token(websocket, token)

    async with AsyncSessionLocal() as db:
        try:
            das = await resolve_das(db, das_id)
        except SiagaDASException:
            await websocket.close(code=1008)
            return

        is_authorized = await verify_siren_hub_or_device_token(
            db, raw_token=raw_token, das_id=das.das_id
        )
        if not is_authorized:
            await websocket.close(code=1008)
            return

    resolved_das_id = das.das_id
    await siren_ws_hub.connect(resolved_das_id, websocket)

    try:
        while True:
            try:
                message = await websocket.receive_json()
            except ValueError:
                await websocket.send_json(
                    {
                        "type": "ERROR",
                        "code": "VALIDATION_ERROR",
                        "message": "Format pesan WebSocket wajib berupa JSON valid.",
                    }
                )
                continue

            if not isinstance(message, dict):
                await websocket.send_json(
                    {
                        "type": "ERROR",
                        "code": "VALIDATION_ERROR",
                        "message": "Payload JSON WebSocket wajib berupa objek.",
                    }
                )
                continue

            msg_type = str(message.get("type") or "").upper()
            if msg_type == "HEARTBEAT":
                raw_ids = message.get("siren_ids")
                if not isinstance(raw_ids, list):
                    await websocket.send_json(
                        {
                            "type": "ERROR",
                            "code": "VALIDATION_ERROR",
                            "message": "HEARTBEAT wajib menyertakan array siren_ids.",
                        }
                    )
                    continue

                siren_ids = [str(item).strip() for item in raw_ids if str(item).strip()]
                sent_at = _parse_iso_datetime(message.get("sent_at"))
                async with AsyncSessionLocal() as db:
                    online_ids = await apply_heartbeat_for_sirens(
                        db,
                        das_id=resolved_das_id,
                        online_siren_ids=siren_ids,
                        sent_at=sent_at,
                        mark_missing_offline=True,
                    )
                await websocket.send_json(
                    {
                        "type": "HEARTBEAT_OK",
                        "das_id": resolved_das_id,
                        "online_siren_ids": online_ids,
                    }
                )
            elif msg_type == "ACK":
                target_siren_id = str(message.get("siren_id") or "").strip()
                if not target_siren_id:
                    await websocket.send_json(
                        {
                            "type": "ERROR",
                            "code": "VALIDATION_ERROR",
                            "message": "ACK wajib menyertakan siren_id.",
                        }
                    )
                    continue
                try:
                    ack_req = SirenAckRequest.model_validate(
                        {
                            "alert_id": message.get("alert_id"),
                            "acked_by": message.get("acked_by"),
                            "acked_at": message.get("acked_at"),
                        }
                    )
                except ValidationError as exc:
                    await websocket.send_json(
                        {
                            "type": "ERROR",
                            "code": "VALIDATION_ERROR",
                            "message": "Payload ACK tidak valid.",
                            "details": exc.errors(),
                        }
                    )
                    continue

                async with AsyncSessionLocal() as db:
                    try:
                        delivery = await record_siren_ack(
                            db,
                            alert_id=ack_req.alert_id,
                            siren_id=target_siren_id,
                            acked_by=ack_req.acked_by,
                            acked_at=ack_req.acked_at,
                        )
                    except SiagaDASException as exc:
                        await websocket.send_json(
                            {
                                "type": "ERROR",
                                "code": exc.code,
                                "message": exc.message,
                            }
                        )
                        continue

                await websocket.send_json(
                    {
                        "type": "ACK_OK",
                        "alert_id": delivery.alert_id,
                        "siren_id": target_siren_id,
                        "delivery_status": delivery.delivery_status,
                    }
                )
            else:
                await websocket.send_json(
                    {
                        "type": "ERROR",
                        "code": "VALIDATION_ERROR",
                        "message": f"Tipe pesan WebSocket '{msg_type}' tidak dikenali.",
                    }
                )
    except WebSocketDisconnect:
        pass
    finally:
        await siren_ws_hub.disconnect(resolved_das_id, websocket)
