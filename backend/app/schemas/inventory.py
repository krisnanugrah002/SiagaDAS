from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

CommCategory = Literal["WHATSAPP", "SMS_ONLY", "NO_PHONE"]
WaOptInStatus = Literal["PENDING", "OPTED_IN", "OPTED_OUT", "NOT_APPLICABLE"]
VulnerabilityType = Literal["LANSIA", "DISABILITAS", "BALITA_IBU_HAMIL", "TANPA_PONSEL"]
AssetCategory = Literal[
    "SEKOLAH",
    "PUSKESMAS",
    "RUMAH_IBADAH",
    "JEMBATAN",
    "KANTOR_NAGARI",
    "LAINNYA",
]


class ResidentOut(BaseModel):
    resident_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    dusun_name: str
    full_name: str
    comm_category: CommCategory
    phone_number: str | None
    wa_opt_in_status: WaOptInStatus
    wa_last_verified_at: datetime | None
    is_vulnerable: bool
    vulnerability_type: VulnerabilityType | None
    notes: str | None
    is_active: bool
    updated_by: int | None
    updated_at: datetime


class ResidentListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ResidentOut]


class ResidentCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    dusun_name: str = Field(..., min_length=1, max_length=100)
    full_name: str = Field(..., min_length=1, max_length=120)
    comm_category: CommCategory
    phone_number: str | None = Field(default=None, max_length=20)
    wa_opt_in_status: WaOptInStatus | None = None
    is_vulnerable: bool = False
    vulnerability_type: VulnerabilityType | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def validate_comm_and_vulnerability(self) -> "ResidentCreateRequest":
        self.nagari_id = self.nagari_id.strip()
        self.dusun_name = self.dusun_name.strip()
        self.full_name = self.full_name.strip()
        phone = self.phone_number.strip() if self.phone_number is not None else None
        self.phone_number = phone if phone else None

        if self.comm_category in ("WHATSAPP", "SMS_ONLY") and not self.phone_number:
            raise ValueError("phone_number wajib diisi untuk kategori WHATSAPP atau SMS_ONLY")
        if self.comm_category == "NO_PHONE" and self.phone_number is not None:
            raise ValueError("phone_number harus kosong untuk kategori NO_PHONE")

        if self.wa_opt_in_status is None:
            self.wa_opt_in_status = (
                "PENDING" if self.comm_category == "WHATSAPP" else "NOT_APPLICABLE"
            )
        elif self.comm_category != "WHATSAPP" and self.wa_opt_in_status != "NOT_APPLICABLE":
            raise ValueError(
                "wa_opt_in_status harus NOT_APPLICABLE jika comm_category bukan WHATSAPP"
            )

        if self.vulnerability_type is not None:
            self.is_vulnerable = True
        return self


class ResidentUpdateRequest(BaseModel):
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    dusun_name: str | None = Field(default=None, min_length=1, max_length=100)
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    comm_category: CommCategory | None = None
    phone_number: str | None = Field(default=None, max_length=20)
    wa_opt_in_status: WaOptInStatus | None = None
    is_vulnerable: bool | None = None
    vulnerability_type: VulnerabilityType | None = None
    notes: str | None = None
    is_active: bool | None = None


class ResidentImportErrorItem(BaseModel):
    row_number: int
    error: str
    raw_data: dict[str, str] | None = None


class ResidentImportResponse(BaseModel):
    total_rows: int
    imported_count: int
    skipped_count: int
    errors: list[ResidentImportErrorItem]


class CriticalAssetOut(BaseModel):
    asset_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    asset_name: str
    asset_category: AssetCategory
    latitude: float
    longitude: float
    capacity: int | None
    notes: str | None
    is_active: bool


class CriticalAssetListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[CriticalAssetOut]


class CriticalAssetCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    asset_name: str = Field(..., min_length=1, max_length=120)
    asset_category: AssetCategory
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    capacity: int | None = Field(default=None, ge=0)
    notes: str | None = None


class CriticalAssetUpdateRequest(BaseModel):
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    asset_name: str | None = Field(default=None, min_length=1, max_length=120)
    asset_category: AssetCategory | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    capacity: int | None = Field(default=None, ge=0)
    notes: str | None = None
    is_active: bool | None = None


class VolunteerUserOptionOut(BaseModel):
    user_id: int
    username: str
    full_name: str
    role_code: str
    nagari_id: str | None
    nagari_name: str | None = None
    phone_number: str | None
    is_active: bool


class VolunteerUserOptionListResponse(BaseModel):
    total: int
    items: list[VolunteerUserOptionOut]


class VolunteerAssignmentOut(BaseModel):
    assignment_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    volunteer_user_id: int
    volunteer_name: str | None = None
    volunteer_username: str | None = None
    volunteer_phone: str | None = None
    resident_id: int
    resident_name: str | None = None
    resident_dusun: str | None = None
    resident_comm_category: str | None = None
    resident_vulnerability_type: str | None = None
    priority_level: int
    is_active: bool
    notes: str | None
    assigned_at: datetime


class VolunteerAssignmentListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[VolunteerAssignmentOut]


class VolunteerAssignmentCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    volunteer_user_id: int = Field(..., ge=1)
    resident_id: int = Field(..., ge=1)
    priority_level: int = Field(default=1, ge=1, le=3)
    notes: str | None = None


class VolunteerAssignmentUpdateRequest(BaseModel):
    priority_level: int | None = Field(default=None, ge=1, le=3)
    volunteer_user_id: int | None = Field(default=None, ge=1)
    notes: str | None = None
    is_active: bool | None = None
