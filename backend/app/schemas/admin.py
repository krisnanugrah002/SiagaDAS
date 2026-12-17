from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

PositionZone = Literal["HULU", "TENGAH", "HILIR"]
StationHealthStatus = Literal["ONLINE", "LAGGING", "OFFLINE", "MAINTENANCE"]
SirenType = Literal["SIRENE_FISIK", "PENGERAS_SUARA"]
SirenOnlineStatus = Literal["ONLINE", "OFFLINE", "MAINTENANCE"]
ThresholdApprovalStatus = Literal["DRAFT", "APPROVED", "SUPERSEDED", "REJECTED"]
EmergencyContactCategory = Literal[
    "BPBD",
    "PUSKESMAS",
    "WALI_NAGARI",
    "SAR",
    "POLSEK",
    "LAINNYA",
]


def _clean_optional_str(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _clean_required_str(value: str, field_label: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field_label} tidak boleh kosong.")
    return stripped


# ---------------------------------------------------------------------------
# User & Role Schemas (t_user, t_role)
# ---------------------------------------------------------------------------


class RoleOut(BaseModel):
    role_id: int
    role_code: str
    role_name: str
    permissions_json: dict[str, Any] | list[Any]
    description: str | None = None


class RoleListResponse(BaseModel):
    total: int
    items: list[RoleOut]


class RoleUpdateRequest(BaseModel):
    role_name: str | None = Field(default=None, min_length=1, max_length=60)
    permissions_json: dict[str, Any] | list[Any] | None = None
    description: str | None = None

    @field_validator("role_name")
    @classmethod
    def validate_role_name(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Nama peran") if v is not None else None


class UserOut(BaseModel):
    user_id: int
    role_id: int
    role_code: str
    role_name: str
    das_id: str | None = None
    nagari_id: str | None = None
    username: str
    full_name: str
    email: str | None = None
    phone_number: str | None = None
    agency_name: str | None = None
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserListResponse(BaseModel):
    total: int
    items: list[UserOut]


class UserCreateRequest(BaseModel):
    role_id: int
    das_id: str | None = Field(default=None, max_length=8)
    nagari_id: str | None = Field(default=None, max_length=10)
    username: str = Field(..., min_length=3, max_length=60)
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    phone_number: str | None = Field(default=None, max_length=30)
    password: str = Field(..., min_length=8, max_length=128)
    agency_name: str | None = Field(default=None, max_length=120)
    is_active: bool = True

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        return _clean_required_str(v, "Username")

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return _clean_required_str(v, "Nama lengkap")

    @field_validator("das_id", "nagari_id", "email", "phone_number", "agency_name")
    @classmethod
    def normalize_optionals(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class UserUpdateRequest(BaseModel):
    role_id: int | None = None
    das_id: str | None = Field(default=None, max_length=8)
    nagari_id: str | None = Field(default=None, max_length=10)
    username: str | None = Field(default=None, min_length=3, max_length=60)
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    phone_number: str | None = Field(default=None, max_length=30)
    agency_name: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Username") if v is not None else None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Nama lengkap") if v is not None else None

    @field_validator("das_id", "nagari_id", "email", "phone_number", "agency_name")
    @classmethod
    def normalize_optionals(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class UserResetPasswordRequest(BaseModel):
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


class UserResetPasswordResponse(BaseModel):
    user_id: int
    username: str
    generated: bool
    temporary_password: str | None = None
    message: str


# ---------------------------------------------------------------------------
# DAS & Nagari Schemas (t_das, t_nagari)
# ---------------------------------------------------------------------------


class DasOut(BaseModel):
    das_id: str
    das_name: str
    url_slug: str
    description: str | None = None
    boundary_geojson: dict[str, Any] | None = None
    is_active: bool
    created_at: datetime


class DasListResponse(BaseModel):
    total: int
    items: list[DasOut]


class DasCreateRequest(BaseModel):
    das_id: str = Field(..., min_length=1, max_length=8)
    das_name: str = Field(..., min_length=1, max_length=100)
    url_slug: str = Field(..., min_length=1, max_length=60)
    description: str | None = None
    boundary_geojson: dict[str, Any] | None = None
    is_active: bool = True

    @field_validator("das_id", "das_name", "url_slug")
    @classmethod
    def strip_required(cls, v: str) -> str:
        return _clean_required_str(v, "Field DAS")

    @field_validator("description")
    @classmethod
    def strip_desc(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class DasUpdateRequest(BaseModel):
    das_name: str | None = Field(default=None, min_length=1, max_length=100)
    url_slug: str | None = Field(default=None, min_length=1, max_length=60)
    description: str | None = None
    boundary_geojson: dict[str, Any] | None = None
    is_active: bool | None = None

    @field_validator("das_name", "url_slug")
    @classmethod
    def strip_optional_req(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Field DAS") if v is not None else None


class NagariOut(BaseModel):
    nagari_id: str
    das_id: str
    nagari_name: str
    slug: str
    district_name: str
    pilot_cluster: int
    center_lat: float | None = None
    center_lng: float | None = None
    is_active: bool
    created_at: datetime


class NagariListResponse(BaseModel):
    total: int
    items: list[NagariOut]


class NagariCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    das_id: str = Field(..., min_length=1, max_length=8)
    nagari_name: str = Field(..., min_length=1, max_length=120)
    slug: str = Field(..., min_length=1, max_length=80)
    district_name: str = Field(..., min_length=1, max_length=80)
    pilot_cluster: int = Field(default=1, ge=1, le=3)
    center_lat: float | None = Field(default=None, ge=-90, le=90)
    center_lng: float | None = Field(default=None, ge=-180, le=180)
    is_active: bool = True

    @field_validator("nagari_id", "das_id", "nagari_name", "slug", "district_name")
    @classmethod
    def strip_required(cls, v: str) -> str:
        return _clean_required_str(v, "Field Nagari")


class NagariUpdateRequest(BaseModel):
    das_id: str | None = Field(default=None, min_length=1, max_length=8)
    nagari_name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=80)
    district_name: str | None = Field(default=None, min_length=1, max_length=80)
    pilot_cluster: int | None = Field(default=None, ge=1, le=3)
    center_lat: float | None = Field(default=None, ge=-90, le=90)
    center_lng: float | None = Field(default=None, ge=-180, le=180)
    is_active: bool | None = None

    @field_validator("das_id", "nagari_name", "slug", "district_name")
    @classmethod
    def strip_optional_req(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Field Nagari") if v is not None else None


# ---------------------------------------------------------------------------
# Station & Device Token Schemas (t_station, t_device_token)
# ---------------------------------------------------------------------------


class StationOut(BaseModel):
    station_code: str
    das_id: str
    nagari_id: str
    station_name: str
    position_zone: PositionZone
    pilot_cluster: int
    latitude: float
    longitude: float
    health_status: StationHealthStatus
    battery_pct: float | None = None
    installed_at: datetime | None = None
    is_active: bool


class StationListResponse(BaseModel):
    total: int
    items: list[StationOut]


class StationCreateRequest(BaseModel):
    station_code: str = Field(..., min_length=1, max_length=16)
    das_id: str = Field(..., min_length=1, max_length=8)
    nagari_id: str = Field(..., min_length=1, max_length=10)
    station_name: str = Field(..., min_length=1, max_length=120)
    position_zone: PositionZone
    pilot_cluster: int = Field(default=1, ge=1, le=3)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    health_status: StationHealthStatus = "OFFLINE"
    battery_pct: float | None = Field(default=None, ge=0, le=100)
    installed_at: datetime | None = None
    is_active: bool = True

    @field_validator("station_code", "das_id", "nagari_id", "station_name")
    @classmethod
    def strip_required(cls, v: str) -> str:
        return _clean_required_str(v, "Field Titik Pantau")


class StationUpdateRequest(BaseModel):
    das_id: str | None = Field(default=None, min_length=1, max_length=8)
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    station_name: str | None = Field(default=None, min_length=1, max_length=120)
    position_zone: PositionZone | None = None
    pilot_cluster: int | None = Field(default=None, ge=1, le=3)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    health_status: StationHealthStatus | None = None
    battery_pct: float | None = Field(default=None, ge=0, le=100)
    installed_at: datetime | None = None
    is_active: bool | None = None

    @field_validator("das_id", "nagari_id", "station_name")
    @classmethod
    def strip_optional_req(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Field Titik Pantau") if v is not None else None


class DeviceTokenOut(BaseModel):
    token_id: int
    station_code: str
    token_hash_preview: str
    token_label: str | None = None
    is_active: bool
    issued_at: datetime
    revoked_at: datetime | None = None
    created_by: int


class DeviceTokenListResponse(BaseModel):
    total: int
    items: list[DeviceTokenOut]


class DeviceTokenIssueRequest(BaseModel):
    station_code: str = Field(..., min_length=1, max_length=16)
    token_label: str | None = Field(default=None, max_length=80)
    revoke_existing: bool = False

    @field_validator("station_code")
    @classmethod
    def strip_station(cls, v: str) -> str:
        return _clean_required_str(v, "Kode titik pantau")

    @field_validator("token_label")
    @classmethod
    def strip_label(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class DeviceTokenIssueResponse(DeviceTokenOut):
    raw_token: str


# ---------------------------------------------------------------------------
# Siren Master Schemas (t_siren)
# ---------------------------------------------------------------------------


class SirenOut(BaseModel):
    siren_id: str
    nagari_id: str
    das_id: str | None = None
    siren_name: str
    siren_type: SirenType
    latitude: float
    longitude: float
    online_status: SirenOnlineStatus
    power_source: str | None = None
    has_token: bool
    last_heartbeat_at: datetime | None = None
    is_active: bool


class SirenCreateResponse(SirenOut):
    raw_token: str | None = None


class SirenListResponse(BaseModel):
    total: int
    items: list[SirenOut]


class SirenCreateRequest(BaseModel):
    siren_id: str = Field(..., min_length=1, max_length=10)
    nagari_id: str = Field(..., min_length=1, max_length=10)
    siren_name: str = Field(..., min_length=1, max_length=120)
    siren_type: SirenType
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    online_status: SirenOnlineStatus = "OFFLINE"
    power_source: str | None = Field(default=None, max_length=32)
    issue_token: bool = True
    is_active: bool = True

    @field_validator("siren_id", "nagari_id", "siren_name")
    @classmethod
    def strip_required(cls, v: str) -> str:
        return _clean_required_str(v, "Field Sirene")

    @field_validator("power_source")
    @classmethod
    def strip_power(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class SirenUpdateRequest(BaseModel):
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    siren_name: str | None = Field(default=None, min_length=1, max_length=120)
    siren_type: SirenType | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    online_status: SirenOnlineStatus | None = None
    power_source: str | None = Field(default=None, max_length=32)
    is_active: bool | None = None

    @field_validator("nagari_id", "siren_name")
    @classmethod
    def strip_optional_req(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Field Sirene") if v is not None else None

    @field_validator("power_source")
    @classmethod
    def strip_power(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class SirenRotateTokenResponse(BaseModel):
    siren_id: str
    raw_token: str
    message: str


# ---------------------------------------------------------------------------
# Threshold Version Schemas (t_threshold_version)
# ---------------------------------------------------------------------------


def _validate_threshold_order(
    waspada_rain: float | None,
    siaga_rain: float | None,
    awas_rain: float | None,
    waspada_water: float | None,
    siaga_water: float | None,
    awas_water: float | None,
) -> None:
    if None not in (waspada_rain, siaga_rain, awas_rain):
        if not (0 <= waspada_rain <= siaga_rain <= awas_rain):  # type: ignore[operator]
            raise ValueError(
                "Ambang curah hujan harus memenuhi 0 <= waspada_rain_mm <= siaga_rain_mm <= awas_rain_mm."
            )
    if None not in (waspada_water, siaga_water, awas_water):
        if not (0 <= waspada_water <= siaga_water <= awas_water):  # type: ignore[operator]
            raise ValueError(
                "Ambang TMA harus memenuhi 0 <= waspada_water_cm <= siaga_water_cm <= awas_water_cm."
            )


class ThresholdVersionOut(BaseModel):
    threshold_version_id: int
    station_code: str
    version_no: int
    waspada_rain_mm: float
    siaga_rain_mm: float
    awas_rain_mm: float
    waspada_water_cm: float
    siaga_water_cm: float
    awas_water_cm: float
    approval_status: ThresholdApprovalStatus
    bpbd_approved_by: int | None = None
    dpu_approval_ref: str | None = None
    bmkg_approval_ref: str | None = None
    effective_from: datetime | None = None
    effective_to: datetime | None = None
    is_active: bool
    change_reason: str
    created_by: int
    created_at: datetime


class ThresholdVersionListResponse(BaseModel):
    total: int
    items: list[ThresholdVersionOut]


class ThresholdCreateRequest(BaseModel):
    station_code: str = Field(..., min_length=1, max_length=16)
    waspada_rain_mm: float = Field(..., ge=0)
    siaga_rain_mm: float = Field(..., ge=0)
    awas_rain_mm: float = Field(..., ge=0)
    waspada_water_cm: float = Field(..., ge=0)
    siaga_water_cm: float = Field(..., ge=0)
    awas_water_cm: float = Field(..., ge=0)
    dpu_approval_ref: str | None = Field(default=None, max_length=80)
    bmkg_approval_ref: str | None = Field(default=None, max_length=80)
    change_reason: str = Field(..., min_length=1)
    activate_immediately: bool = False

    @field_validator("station_code", "change_reason")
    @classmethod
    def strip_req(cls, v: str) -> str:
        return _clean_required_str(v, "Field Ambang Batas")

    @field_validator("dpu_approval_ref", "bmkg_approval_ref")
    @classmethod
    def strip_refs(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)

    @model_validator(mode="after")
    def validate_thresholds(self) -> "ThresholdCreateRequest":
        _validate_threshold_order(
            self.waspada_rain_mm,
            self.siaga_rain_mm,
            self.awas_rain_mm,
            self.waspada_water_cm,
            self.siaga_water_cm,
            self.awas_water_cm,
        )
        return self


class ThresholdUpdateRequest(BaseModel):
    waspada_rain_mm: float | None = Field(default=None, ge=0)
    siaga_rain_mm: float | None = Field(default=None, ge=0)
    awas_rain_mm: float | None = Field(default=None, ge=0)
    waspada_water_cm: float | None = Field(default=None, ge=0)
    siaga_water_cm: float | None = Field(default=None, ge=0)
    awas_water_cm: float | None = Field(default=None, ge=0)
    dpu_approval_ref: str | None = Field(default=None, max_length=80)
    bmkg_approval_ref: str | None = Field(default=None, max_length=80)
    change_reason: str | None = Field(default=None, min_length=1)

    @field_validator("change_reason")
    @classmethod
    def strip_reason(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Alasan perubahan") if v is not None else None

    @field_validator("dpu_approval_ref", "bmkg_approval_ref")
    @classmethod
    def strip_refs(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class ThresholdActivateRequest(BaseModel):
    dpu_approval_ref: str | None = Field(default=None, max_length=80)
    bmkg_approval_ref: str | None = Field(default=None, max_length=80)

    @field_validator("dpu_approval_ref", "bmkg_approval_ref")
    @classmethod
    def strip_refs(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class ThresholdActivateResponse(BaseModel):
    activated: ThresholdVersionOut
    superseded_version_ids: list[int]


# ---------------------------------------------------------------------------
# Emergency Contact Schemas (t_emergency_contact)
# ---------------------------------------------------------------------------


class EmergencyContactOut(BaseModel):
    contact_id: int
    das_id: str | None = None
    nagari_id: str | None = None
    label: str
    phone_number: str
    category: EmergencyContactCategory
    display_order: int
    is_active: bool
    updated_by: int | None = None
    updated_at: datetime


class EmergencyContactListResponse(BaseModel):
    total: int
    items: list[EmergencyContactOut]


class EmergencyContactCreateRequest(BaseModel):
    das_id: str | None = Field(default=None, max_length=8)
    nagari_id: str | None = Field(default=None, max_length=10)
    label: str = Field(..., min_length=1, max_length=120)
    phone_number: str = Field(..., min_length=3, max_length=30)
    category: EmergencyContactCategory
    display_order: int = Field(default=1, ge=0, le=32767)
    is_active: bool = True

    @field_validator("label", "phone_number")
    @classmethod
    def strip_req(cls, v: str) -> str:
        return _clean_required_str(v, "Kontak Darurat")

    @field_validator("das_id", "nagari_id")
    @classmethod
    def strip_opt(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)


class EmergencyContactUpdateRequest(BaseModel):
    das_id: str | None = Field(default=None, max_length=8)
    nagari_id: str | None = Field(default=None, max_length=10)
    label: str | None = Field(default=None, min_length=1, max_length=120)
    phone_number: str | None = Field(default=None, min_length=3, max_length=30)
    category: EmergencyContactCategory | None = None
    display_order: int | None = Field(default=None, ge=0, le=32767)
    is_active: bool | None = None

    @field_validator("label", "phone_number")
    @classmethod
    def strip_opt_req(cls, v: str | None) -> str | None:
        return _clean_required_str(v, "Kontak Darurat") if v is not None else None

    @field_validator("das_id", "nagari_id")
    @classmethod
    def strip_opt(cls, v: str | None) -> str | None:
        return _clean_optional_str(v)
