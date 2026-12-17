from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal
from uuid import uuid4

import httpx

from app.core.config import settings


@dataclass(frozen=True, slots=True)
class ChannelSendResult:
    """Hasil pengiriman satu pesan melalui adaptor NotificationChannel."""

    success: bool
    delivery_status: Literal["SENT", "FAILED", "QUEUED"]
    provider_message_id: str | None = None
    failure_reason: str | None = None


class NotificationChannel(ABC):
    """Antarmuka adaptor kanal pengiriman notifikasi SiagaDAS."""

    channel_name: str

    @abstractmethod
    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        """Mengirim pesan melalui kanal terkait dan mengembalikan ChannelSendResult."""


class WhatsAppChannel(NotificationChannel):
    """Adaptor WhatsApp Cloud API (Meta) dengan dukungan mode mock demo."""

    channel_name = "WHATSAPP"

    def __init__(
        self,
        *,
        mode: str | None = None,
        api_url: str | None = None,
        phone_number_id: str | None = None,
        access_token: str | None = None,
    ) -> None:
        self.mode = (mode or settings.NOTIFICATION_WA_MODE or "mock").strip().lower()
        self.api_url = (api_url or settings.WHATSAPP_CLOUD_API_URL).rstrip("/")
        self.phone_number_id = phone_number_id or settings.WHATSAPP_PHONE_NUMBER_ID
        self.access_token = access_token or settings.WHATSAPP_ACCESS_TOKEN

    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        cleaned_phone = (recipient or "").strip()
        if not cleaned_phone or len("".join(ch for ch in cleaned_phone if ch.isdigit())) < 8:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason="Nomor WhatsApp penerima tidak valid atau kosong.",
            )

        if self.mode != "meta":
            return ChannelSendResult(
                success=True,
                delivery_status="SENT",
                provider_message_id=f"wa-mock-{uuid4().hex[:12]}",
            )

        if not self.phone_number_id or not self.access_token:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason="Konfigurasi WhatsApp Cloud API (phone_number_id/access_token) belum lengkap.",
            )

        endpoint = f"{self.api_url}/{self.phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": cleaned_phone,
            "type": "text",
            "text": {"preview_url": True, "body": message},
        }
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(endpoint, json=payload, headers=headers)
            if 200 <= res.status_code < 300:
                body = res.json()
                messages = body.get("messages") or []
                msg_id = messages[0].get("id") if messages else f"wa-meta-{uuid4().hex[:12]}"
                return ChannelSendResult(
                    success=True,
                    delivery_status="SENT",
                    provider_message_id=str(msg_id),
                )
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason=f"Meta API HTTP {res.status_code}: {res.text[:180]}",
            )
        except Exception as exc:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason=f"Gagal menghubungi WhatsApp Cloud API: {exc}",
            )


class WebNotificationChannel(NotificationChannel):
    """Adaptor notifikasi web internal untuk dashboard aktor SiagaDAS."""

    channel_name = "WEB"

    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        if not recipient:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason="Penerima notifikasi web tidak ditentukan.",
            )
        return ChannelSendResult(
            success=True,
            delivery_status="SENT",
            provider_message_id=f"web-{uuid4().hex[:12]}",
        )


class SmsMockChannel(NotificationChannel):
    """Adaptor mock log SMS_DIRECT untuk warga kategori SMS_ONLY (sesuai PRD 8.4)."""

    channel_name = "SMS_DIRECT"

    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        cleaned_phone = (recipient or "").strip()
        if not cleaned_phone:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason="Nomor ponsel penerima SMS_ONLY kosong.",
            )
        return ChannelSendResult(
            success=True,
            delivery_status="SENT",
            provider_message_id=f"sms-log-{uuid4().hex[:12]}",
        )


class SirenChannel(NotificationChannel):
    """Adaptor SirenChannel yang merepresentasikan pengiriman via WebSocket Hub Sirine (BE-10)."""

    channel_name = "SIREN"

    async def send(
        self,
        *,
        recipient: str | None,
        message: str,
        template_name: str | None = None,
    ) -> ChannelSendResult:
        if not recipient:
            return ChannelSendResult(
                success=False,
                delivery_status="FAILED",
                failure_reason="siren_id target tidak ditentukan.",
            )
        return ChannelSendResult(
            success=True,
            delivery_status="SENT",
            provider_message_id=f"siren-ws-{recipient}-{uuid4().hex[:8]}",
        )
