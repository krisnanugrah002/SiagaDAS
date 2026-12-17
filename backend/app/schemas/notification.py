from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

TemplateChannel = Literal["WHATSAPP", "SMS", "SIREN_TTS", "WEB"]
TemplateAlertLevel = Literal[
    "WASPADA",
    "SIAGA",
    "AWAS",
    "FALSE_ALARM_CLARIFICATION",
    "OPT_IN",
]
WaApprovalStatus = Literal["DRAFT", "PENDING", "APPROVED", "REJECTED"]


class MessageTemplateCreateRequest(BaseModel):
    """Payload pembuatan templat pesan multikanal (t_message_template)."""

    template_code: str = Field(..., min_length=1, max_length=40)
    channel: TemplateChannel
    alert_level: TemplateAlertLevel
    wa_template_name: str | None = Field(default=None, max_length=100)
    wa_approval_status: WaApprovalStatus | None = None
    body_text: str = Field(..., min_length=1, max_length=4000)
    is_active: bool = True

    @field_validator("template_code", "body_text")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field tidak boleh kosong.")
        return cleaned

    @field_validator("wa_template_name")
    @classmethod
    def normalize_wa_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MessageTemplateUpdateRequest(BaseModel):
    """Payload pembaruan templat pesan multikanal."""

    channel: TemplateChannel | None = None
    alert_level: TemplateAlertLevel | None = None
    wa_template_name: str | None = Field(default=None, max_length=100)
    wa_approval_status: WaApprovalStatus | None = None
    body_text: str | None = Field(default=None, min_length=1, max_length=4000)
    is_active: bool | None = None

    @field_validator("body_text")
    @classmethod
    def strip_body(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("body_text tidak boleh kosong.")
        return cleaned


class MessageTemplateOut(BaseModel):
    """Representasi templat pesan multikanal."""

    template_id: int
    template_code: str
    channel: TemplateChannel
    alert_level: TemplateAlertLevel
    wa_template_name: str | None = None
    wa_approval_status: WaApprovalStatus | None = None
    body_text: str
    is_active: bool
    updated_by: int | None = None
    updated_at: datetime


class MessageTemplateListResponse(BaseModel):
    """Respons daftar templat pesan."""

    total: int
    items: list[MessageTemplateOut]


class ChannelDeliverySummaryOut(BaseModel):
    """Ringkasan progres pengiriman per kanal."""

    channel: str
    total: int
    queued: int
    sent: int
    delivered: int
    failed: int
    acked: int


class AlertDeliveryItemOut(BaseModel):
    """Item log pengiriman t_alert_delivery."""

    delivery_id: int
    alert_id: int
    template_id: int | None = None
    channel: str
    recipient_type: str
    resident_id: int | None = None
    user_id: int | None = None
    siren_id: str | None = None
    recipient_name: str
    recipient_contact: str | None = None
    provider_message_id: str | None = None
    delivery_status: str
    failure_reason: str | None = None
    queued_at: datetime
    sent_at: datetime | None = None
    delivered_or_acked_at: datetime | None = None


class AlertDeliveryListResponse(BaseModel):
    """Respons log pengiriman multikanal per peringatan beserta ringkasan progres."""

    alert_id: int
    rendered_messages: dict[str, str]
    channel_summary: list[ChannelDeliverySummaryOut]
    total: int
    items: list[AlertDeliveryItemOut]


class DeliveryRetryRequest(BaseModel):
    """Payload opsional untuk memicu ulang pengiriman FAILED tertentu."""

    delivery_ids: list[int] | None = None


class DeliveryActionSummaryResponse(BaseModel):
    """Ringkasan hasil retry atau pengiriman klarifikasi."""

    alert_id: int
    processed_count: int
    sent_count: int
    failed_count: int


class VolunteerAssistanceItemOut(BaseModel):
    """Item pendampingan pintu ke pintu untuk warga NO_PHONE/rentan."""

    assignment_id: int
    nagari_id: str
    nagari_name: str
    resident_id: int
    resident_name: str
    dusun_name: str
    comm_category: str
    is_vulnerable: bool
    vulnerability_type: str | None = None
    volunteer_user_id: int
    volunteer_name: str
    volunteer_phone: str | None = None
    priority_level: int
    notes: str | None = None


class VolunteerAssistanceListResponse(BaseModel):
    """Respons daftar pendampingan relawan untuk warga tanpa ponsel/rentan pada peringatan."""

    alert_id: int
    total: int
    items: list[VolunteerAssistanceItemOut]
