from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

RouteConditionStatus = Literal["LAYAK", "PERLU_PERBAIKAN", "TERPUTUS"]


def build_gmaps_search_url(latitude: float, longitude: float) -> str:
    """Membuat tautan pencarian Google Maps untuk koordinat titik kumpul."""
    return f"https://www.google.com/maps/search/?api=1&query={latitude:.6f},{longitude:.6f}"


def build_gmaps_dir_url(latitude: float, longitude: float) -> str:
    """Membuat tautan navigasi berjalan kaki Google Maps menuju titik kumpul."""
    return (
        f"https://www.google.com/maps/dir/?api=1"
        f"&destination={latitude:.6f},{longitude:.6f}&travelmode=walking"
    )


def _validate_geojson_geometry(geom: Any) -> dict[str, Any]:
    """Memvalidasi geometri GeoJSON LineString atau MultiLineString."""
    if not isinstance(geom, dict):
        raise ValueError("geojson_geom harus berupa objek JSON.")

    geom_type = geom.get("type")
    coords = geom.get("coordinates")
    if geom_type not in ("LineString", "MultiLineString"):
        raise ValueError("geojson_geom.type harus bernilai 'LineString' atau 'MultiLineString'.")
    if not isinstance(coords, list):
        raise ValueError("geojson_geom.coordinates harus berupa array.")

    def _is_valid_point(pt: Any) -> bool:
        return (
            isinstance(pt, (list, tuple))
            and len(pt) >= 2
            and isinstance(pt[0], (int, float))
            and isinstance(pt[1], (int, float))
            and not isinstance(pt[0], bool)
            and not isinstance(pt[1], bool)
            and -180.0 <= float(pt[0]) <= 180.0
            and -90.0 <= float(pt[1]) <= 90.0
        )

    if geom_type == "LineString":
        if len(coords) < 2 or not all(_is_valid_point(pt) for pt in coords):
            raise ValueError(
                "LineString minimal memiliki 2 titik koordinat [lng, lat] yang valid."
            )
    else:
        if len(coords) < 1 or not all(
            isinstance(line, list) and len(line) >= 2 and all(_is_valid_point(pt) for pt in line)
            for line in coords
        ):
            raise ValueError(
                "MultiLineString minimal memiliki 1 segmen dengan masing-masing 2 titik [lng, lat]."
            )

    return geom


class AssemblyPointOut(BaseModel):
    assembly_point_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    point_name: str
    address_desc: str | None
    latitude: float
    longitude: float
    capacity: int | None
    gmaps_search_url: str
    gmaps_dir_url: str
    is_active: bool
    updated_at: datetime


class AssemblyPointListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AssemblyPointOut]


class AssemblyPointCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    point_name: str = Field(..., min_length=1, max_length=120)
    address_desc: str | None = None
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    capacity: int | None = Field(default=None, ge=0)


class AssemblyPointUpdateRequest(BaseModel):
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    point_name: str | None = Field(default=None, min_length=1, max_length=120)
    address_desc: str | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    capacity: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class EvacuationRouteOut(BaseModel):
    route_id: int
    nagari_id: str
    nagari_name: str | None = None
    das_id: str | None = None
    assembly_point_id: int
    assembly_point_name: str | None = None
    route_name: str
    geojson_geom: dict[str, Any]
    length_meters: float | None
    estimated_minutes: int | None
    condition_status: RouteConditionStatus
    version_no: int
    is_active: bool
    updated_by: int | None
    updated_at: datetime


class EvacuationRouteListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EvacuationRouteOut]


class EvacuationRouteCreateRequest(BaseModel):
    nagari_id: str = Field(..., min_length=1, max_length=10)
    assembly_point_id: int = Field(..., ge=1)
    route_name: str = Field(..., min_length=1, max_length=120)
    geojson_geom: dict[str, Any]
    length_meters: float | None = Field(default=None, ge=0.0)
    estimated_minutes: int | None = Field(default=None, ge=1)
    condition_status: RouteConditionStatus = "LAYAK"

    @field_validator("geojson_geom")
    @classmethod
    def validate_geojson(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _validate_geojson_geometry(value)


class EvacuationRouteUpdateRequest(BaseModel):
    nagari_id: str | None = Field(default=None, min_length=1, max_length=10)
    assembly_point_id: int | None = Field(default=None, ge=1)
    route_name: str | None = Field(default=None, min_length=1, max_length=120)
    geojson_geom: dict[str, Any] | None = None
    length_meters: float | None = Field(default=None, ge=0.0)
    estimated_minutes: int | None = Field(default=None, ge=1)
    condition_status: RouteConditionStatus | None = None
    is_active: bool | None = None

    @field_validator("geojson_geom")
    @classmethod
    def validate_geojson_optional(
        cls, value: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        return _validate_geojson_geometry(value)


class PublicActiveAlertOut(BaseModel):
    alert_id: int
    alert_level: str
    is_false_alarm: bool
    message: str
    triggered_at: datetime


class PublicAssemblyPointOut(BaseModel):
    assembly_point_id: int
    point_name: str
    address_desc: str | None
    latitude: float
    longitude: float
    capacity: int | None
    gmaps_search_url: str
    gmaps_dir_url: str


class PublicEvacuationRouteOut(BaseModel):
    route_id: int
    route_name: str
    condition_status: RouteConditionStatus
    estimated_minutes: int | None
    geojson_geom: dict[str, Any]


class PublicHotlineOut(BaseModel):
    label: str
    phone_number: str
    category: str


class PublicNagariInfoResponse(BaseModel):
    nagari_id: str
    nagari_name: str
    das_name: str
    current_status: str
    active_alert: PublicActiveAlertOut | None
    assembly_points: list[PublicAssemblyPointOut]
    evacuation_routes: list[PublicEvacuationRouteOut]
    hotlines: list[PublicHotlineOut]
    updated_at: datetime
