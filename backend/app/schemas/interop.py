from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

GeoJsonLayer = Literal["all", "routes", "assembly_points", "stations", "critical_assets"]


class AuditLogOut(BaseModel):
    audit_id: int
    user_id: int | None
    username: str | None = None
    actor_label: str
    action_type: str
    entity_name: str
    entity_id: str
    old_value: dict[str, Any] | list[Any] | None = None
    new_value: dict[str, Any] | list[Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AuditLogOut]


class CapJsonFeedResponse(BaseModel):
    spec_version: str = "CAP-1.2"
    generated_at: datetime
    total: int
    alerts: list[dict[str, Any]]


class GeoJsonFeatureOut(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: str | None = None
    properties: dict[str, Any]
    geometry: dict[str, Any]


class GeoJsonFeatureCollectionResponse(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    generated_at: datetime
    layer: GeoJsonLayer
    das_id: str | None = None
    nagari_id: str | None = None
    total_features: int
    features: list[GeoJsonFeatureOut]
