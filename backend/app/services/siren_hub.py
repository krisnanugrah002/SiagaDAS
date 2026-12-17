import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import SiagaDASException
from app.core.security import hash_token
from app.db.session import AsyncSessionLocal
from app.models import (
    Alert,
    AlertDelivery,
    AlertStation,
    AssemblyPoint,
    Das,
    Nagari,
    Siren,
    Station,
)
from app.schemas.siren import (
    SirenAlertAssemblyPointOut,
    SirenAlertPayloadOut,
)
from app.services.alert_workflow import AlertHookEvent, register_alert_dispatch_hook

logger = logging.getLogger("siagadas.siren_hub")

SIREN_DISPATCH_ALLOWED_LEVELS: frozenset[str] = frozenset({"SIAGA", "AWAS"})
SIREN_DISPATCH_ALLOWED_STATUSES: frozenset[str] = frozenset({"CONFIRMED", "FAILSAFE_SENT"})


class SirenWebSocketHub:
    """Manajer koneksi WebSocket per DAS untuk Web Sirene Virtual (/das1-/das3)."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, das_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[das_id].add(websocket)

    async def disconnect(self, das_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(das_id)
            if conns is not None:
                conns.discard(websocket)
                if not conns:
                    self._connections.pop(das_id, None)

    async def active_connection_count(self, das_id: str) -> int:
        async with self._lock:
            return len(self._connections.get(das_id, set()))

    async def broadcast_json(self, das_id: str, payload: dict[str, Any]) -> int:
        """Mengirim payload JSON ke seluruh klien WS pada DAS tertentu; mengembalikan jumlah terkirim."""
        async with self._lock:
            targets = list(self._connections.get(das_id, set()))

        if not targets:
            return 0

        encoded = jsonable_encoder(payload)
        sent_count = 0
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(encoded)
                sent_count += 1
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                conns = self._connections.get(das_id)
                if conns is not None:
                    for ws in stale:
                        conns.discard(ws)
                    if not conns:
                        self._connections.pop(das_id, None)
        return sent_count


siren_ws_hub = SirenWebSocketHub()


async def resolve_das(db: AsyncSession, das_id_or_slug: str) -> Das:
    """Mengambil DAS berdasarkan das_id (DAS1) atau url_slug (das1)."""
    normalized = das_id_or_slug.strip()
    das = (
        await db.execute(
            select(Das).where(
                Das.is_active.is_(True),
                (Das.das_id == normalized) | (func.lower(Das.url_slug) == normalized.lower()),
            )
        )
    ).scalar_one_or_none()
    if das is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"DAS '{das_id_or_slug}' tidak ditemukan.",
        )
    return das


async def verify_siren_hub_or_device_token(
    db: AsyncSession,
    *,
    raw_token: str | None,
    das_id: str | None = None,
    target_siren: Siren | None = None,
) -> bool:
    """Memverifikasi SIREN_HUB_TOKEN bersama atau token per-sirene (siren_token_hash)."""
    if not raw_token or not raw_token.strip():
        return False

    cleaned = raw_token.strip()
    if cleaned == settings.SIREN_HUB_TOKEN:
        return True

    token_hash = hash_token(cleaned)
    if target_siren is not None:
        return target_siren.siren_token_hash == token_hash

    stmt = (
        select(Siren)
        .join(Nagari, Siren.nagari_id == Nagari.nagari_id)
        .where(Siren.is_active.is_(True), Siren.siren_token_hash == token_hash)
    )
    if das_id is not None:
        stmt = stmt.where(Nagari.das_id == das_id)
    matched = (await db.execute(stmt)).scalar_one_or_none()
    return matched is not None


async def resolve_target_sirens_for_alert(
    db: AsyncSession,
    alert: Alert,
) -> list[tuple[Siren, Nagari]]:
    """Menentukan daftar sirene target dari gabungan alert.nagari_id + t_alert_station (atau semua DAS)."""
    nagari_ids: set[str] = set()
    if alert.nagari_id is not None:
        nagari_ids.add(alert.nagari_id)

    station_nagaris = (
        await db.execute(
            select(Station.nagari_id)
            .join(AlertStation, AlertStation.station_code == Station.station_code)
            .where(AlertStation.alert_id == alert.alert_id)
        )
    ).scalars().all()
    for n_id in station_nagaris:
        if n_id:
            nagari_ids.add(n_id)

    stmt = (
        select(Siren, Nagari)
        .join(Nagari, Siren.nagari_id == Nagari.nagari_id)
        .where(Siren.is_active.is_(True), Nagari.das_id == alert.das_id)
    )
    if nagari_ids:
        stmt = stmt.where(Siren.nagari_id.in_(sorted(nagari_ids)))
    stmt = stmt.order_by(Siren.siren_id.asc())

    rows = (await db.execute(stmt)).all()
    return [(row[0], row[1]) for row in rows]


def _build_gmaps_dir_url(latitude: float, longitude: float) -> str:
    """Membuat tautan arah jalan kaki Google Maps tanpa API key."""
    return f"https://www.google.com/maps/dir/?api=1&destination={latitude:.6f},{longitude:.6f}&travelmode=walking"


def _build_alert_message_text(alert: Alert, area_label: str) -> str:
    """Menyusun teks pesan peringatan ringkas untuk sirine & TTS."""
    if isinstance(alert.validation_summary, dict):
        explicit_msg = alert.validation_summary.get("message") or alert.validation_summary.get(
            "manual_reason"
        )
        if explicit_msg:
            return str(explicit_msg)
    if alert.alert_level == "AWAS":
        return f"Status AWAS di {area_label}. Banjir bandang mengancam, segera evakuasi ke titik kumpul aman."
    return f"Status SIAGA di {area_label}. Tinggi muka air meningkat, bersiap evakuasi ke titik kumpul aman."


async def build_siren_alert_payload(
    db: AsyncSession,
    alert: Alert,
    target_siren_pairs: list[tuple[Siren, Nagari]] | None = None,
    override_siren_ids: list[str] | None = None,
) -> SirenAlertPayloadOut:
    """Membangun payload ALERT standar kontrak WebSocket & active-alerts."""
    pairs = (
        target_siren_pairs
        if target_siren_pairs is not None
        else await resolve_target_sirens_for_alert(db, alert)
    )
    siren_ids = (
        override_siren_ids
        if override_siren_ids is not None
        else [siren.siren_id for siren, _nag in pairs]
    )

    das_name = (
        await db.execute(select(Das.das_name).where(Das.das_id == alert.das_id))
    ).scalar_one_or_none() or alert.das_id

    primary_nagari: Nagari | None = None
    if alert.nagari_id is not None:
        primary_nagari = (
            await db.execute(select(Nagari).where(Nagari.nagari_id == alert.nagari_id))
        ).scalar_one_or_none()
    if primary_nagari is None and pairs:
        primary_nagari = pairs[0][1]

    nagari_name = primary_nagari.nagari_name if primary_nagari is not None else das_name
    nagari_slug = primary_nagari.slug if primary_nagari is not None else alert.das_id.lower()

    target_nagari_ids = sorted({nag.nagari_id for _s, nag in pairs})
    ap_rows: list[AssemblyPoint] = []
    if target_nagari_ids:
        ap_rows = list(
            (
                await db.execute(
                    select(AssemblyPoint)
                    .where(
                        AssemblyPoint.is_active.is_(True),
                        AssemblyPoint.nagari_id.in_(target_nagari_ids),
                    )
                    .order_by(AssemblyPoint.assembly_point_id.asc())
                )
            )
            .scalars()
            .all()
        )

    assembly_points = [
        SirenAlertAssemblyPointOut(
            assembly_point_id=ap.assembly_point_id,
            point_name=ap.point_name,
            gmaps_dir_url=_build_gmaps_dir_url(float(ap.latitude), float(ap.longitude)),
        )
        for ap in ap_rows
    ]

    return SirenAlertPayloadOut(
        alert_id=alert.alert_id,
        das_id=alert.das_id,
        nagari_id=alert.nagari_id,
        nagari_name=nagari_name,
        siren_ids=siren_ids,
        level=alert.alert_level,  # type: ignore[arg-type]
        source_type=alert.source_type,
        confirmation_status=alert.confirmation_status,
        message=_build_alert_message_text(alert, nagari_name),
        assembly_points=assembly_points,
        public_info_url=f"{settings.PUBLIC_BASE_URL.rstrip('/')}/publik/{nagari_slug}",
        triggered_at=alert.triggered_at,
    )


async def apply_heartbeat_for_sirens(
    db: AsyncSession,
    *,
    das_id: str,
    online_siren_ids: list[str],
    sent_at: datetime | None = None,
    mark_missing_offline: bool = True,
) -> list[str]:
    """Memperbarui status ONLINE + last_heartbeat_at sirene di DAS; yang absen menjadi OFFLINE."""
    hb_time = sent_at or datetime.now(timezone.utc)
    das_sirens = (
        await db.execute(
            select(Siren)
            .join(Nagari, Siren.nagari_id == Nagari.nagari_id)
            .where(Siren.is_active.is_(True), Nagari.das_id == das_id)
        )
    ).scalars().all()

    online_set = set(online_siren_ids)
    updated_online: list[str] = []
    for siren in das_sirens:
        if siren.siren_id in online_set:
            if siren.online_status != "MAINTENANCE":
                siren.online_status = "ONLINE"
            siren.last_heartbeat_at = hb_time
            updated_online.append(siren.siren_id)
        elif mark_missing_offline and siren.online_status != "MAINTENANCE":
            siren.online_status = "OFFLINE"

    await db.commit()
    return updated_online


async def record_siren_ack(
    db: AsyncSession,
    *,
    alert_id: int,
    siren_id: str,
    acked_by: str,
    acked_at: datetime | None = None,
) -> AlertDelivery:
    """Mencatat ACK sirine ke t_alert_delivery (delivery_status = 'ACKED')."""
    ack_ts = acked_at or datetime.now(timezone.utc)

    alert = (await db.execute(select(Alert).where(Alert.alert_id == alert_id))).scalar_one_or_none()
    if alert is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Peringatan dengan ID {alert_id} tidak ditemukan.",
        )

    siren = (
        await db.execute(select(Siren).where(Siren.siren_id == siren_id, Siren.is_active.is_(True)))
    ).scalar_one_or_none()
    if siren is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Sirine '{siren_id}' tidak ditemukan.",
        )

    delivery = (
        await db.execute(
            select(AlertDelivery).where(
                AlertDelivery.alert_id == alert_id,
                AlertDelivery.channel == "SIREN",
                AlertDelivery.siren_id == siren_id,
            )
        )
    ).scalar_one_or_none()

    if delivery is None:
        delivery = AlertDelivery(
            alert_id=alert_id,
            channel="SIREN",
            recipient_type="SIREN",
            siren_id=siren_id,
            delivery_status="ACKED",
            provider_message_id=f"ack:{acked_by}"[:120],
            sent_at=ack_ts,
            delivered_or_acked_at=ack_ts,
        )
        db.add(delivery)
    else:
        delivery.delivery_status = "ACKED"
        delivery.sent_at = delivery.sent_at or ack_ts
        delivery.delivered_or_acked_at = ack_ts
        delivery.provider_message_id = f"ack:{acked_by}"[:120]

    await db.commit()
    await db.refresh(delivery)
    return delivery


async def handle_alert_dispatch_hook(event: AlertHookEvent) -> None:
    """Hook BE-09 -> BE-10: membuat t_alert_delivery SIREN dan broadcast WS ALERT / ALERT_CANCELLED."""
    # ADR-03: Level WASPADA tidak pernah membunyikan atau dikirim ke sirine
    if event.alert_level not in SIREN_DISPATCH_ALLOWED_LEVELS:
        return

    async with AsyncSessionLocal() as db:
        alert = (
            await db.execute(select(Alert).where(Alert.alert_id == event.alert_id))
        ).scalar_one_or_none()
        if alert is None:
            return

        pairs = await resolve_target_sirens_for_alert(db, alert)
        siren_ids = [s.siren_id for s, _nag in pairs]
        if not siren_ids:
            return

        if event.event_type == "ALERT_DISPATCHED":
            if alert.confirmation_status not in SIREN_DISPATCH_ALLOWED_STATUSES:
                return

            now_ts = datetime.now(timezone.utc)
            ws_count = await siren_ws_hub.active_connection_count(alert.das_id)

            existing_deliveries = (
                await db.execute(
                    select(AlertDelivery).where(
                        AlertDelivery.alert_id == alert.alert_id,
                        AlertDelivery.channel == "SIREN",
                        AlertDelivery.siren_id.in_(siren_ids),
                    )
                )
            ).scalars().all()
            existing_siren_ids = {d.siren_id for d in existing_deliveries}

            for siren, _nag in pairs:
                if siren.siren_id in existing_siren_ids:
                    continue
                is_delivered_ws = ws_count > 0 and siren.online_status != "OFFLINE"
                db.add(
                    AlertDelivery(
                        alert_id=alert.alert_id,
                        channel="SIREN",
                        recipient_type="SIREN",
                        siren_id=siren.siren_id,
                        delivery_status="SENT" if is_delivered_ws else "QUEUED",
                        sent_at=now_ts if is_delivered_ws else None,
                    )
                )
            await db.commit()

            payload_model = await build_siren_alert_payload(db, alert, target_siren_pairs=pairs)
            await siren_ws_hub.broadcast_json(alert.das_id, payload_model.model_dump(mode="json"))
            return

        if event.event_type == "ALERT_CANCELLED":
            if alert.confirmation_status != "CANCELLED_FALSE_ALARM":
                return

            cancel_reason = "Peringatan dibatalkan (alarm palsu). Kondisi sungai kembali normal."
            if isinstance(alert.validation_summary, dict) and alert.validation_summary.get(
                "false_alarm_reason"
            ):
                cancel_reason = str(alert.validation_summary["false_alarm_reason"])

            cancel_payload = {
                "type": "ALERT_CANCELLED",
                "alert_id": alert.alert_id,
                "das_id": alert.das_id,
                "nagari_id": alert.nagari_id,
                "siren_ids": siren_ids,
                "confirmation_status": "CANCELLED_FALSE_ALARM",
                "is_false_alarm": True,
                "message": cancel_reason,
                "resolved_at": alert.resolved_at or datetime.now(timezone.utc),
            }
            await siren_ws_hub.broadcast_json(alert.das_id, cancel_payload)


def ensure_siren_hook_registered() -> None:
    """Mendaftarkan hook BE-10 ke BE-09 alert workflow secara idempoten."""
    register_alert_dispatch_hook(handle_alert_dispatch_hook)
