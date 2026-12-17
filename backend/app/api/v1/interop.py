from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_roles
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import (
    Alert,
    AssemblyPoint,
    CriticalAsset,
    Das,
    EvacuationRoute,
    Nagari,
    Station,
)
from app.schemas.alert import AlertConfirmationStatus, AlertLevel
from app.schemas.interop import (
    CapJsonFeedResponse,
    GeoJsonFeatureCollectionResponse,
    GeoJsonFeatureOut,
    GeoJsonLayer,
)
from app.services.cap_builder import (
    build_cap_json_payload,
    build_cap_xml_feed,
    build_cap_xml_payload,
)

router = APIRouter(prefix="/interop", tags=["Interoperabilitas CAP & GeoJSON (A6/A1/A7)"])


async def _query_cap_alerts(
    db: AsyncSession,
    *,
    alert_id: int | None = None,
    das_id: str | None = None,
    nagari_id: str | None = None,
    alert_level: AlertLevel | None = None,
    confirmation_status: AlertConfirmationStatus | None = None,
    active_only: bool = False,
    limit: int = 50,
) -> list[tuple[Alert, str, str | None]]:
    filters: list[Any] = []
    if alert_id is not None:
        filters.append(Alert.alert_id == alert_id)
    if das_id:
        filters.append(Alert.das_id == das_id)
    if nagari_id:
        filters.append(Alert.nagari_id == nagari_id)
    if alert_level:
        filters.append(Alert.alert_level == alert_level)
    if confirmation_status:
        filters.append(Alert.confirmation_status == confirmation_status)
    if active_only:
        filters.append(Alert.resolved_at.is_(None))
        filters.append(
            Alert.confirmation_status.in_(["AUTO_SENT", "PENDING", "CONFIRMED", "FAILSAFE_SENT"])
        )

    stmt = (
        select(Alert, Das.das_name, Nagari.nagari_name)
        .join(Das, Alert.das_id == Das.das_id)
        .outerjoin(Nagari, Alert.nagari_id == Nagari.nagari_id)
        .order_by(Alert.triggered_at.desc(), Alert.alert_id.desc())
        .limit(limit)
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    if alert_id is not None and not rows:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Peringatan #{alert_id} untuk ekspor CAP tidak ditemukan.",
            details={"alert_id": alert_id},
        )
    return [(r[0], r[1], r[2]) for r in rows]


@router.get("/cap.json", response_model=CapJsonFeedResponse, status_code=status.HTTP_200_OK)
async def export_cap_json_feed(
    alert_id: int | None = Query(default=None),
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    alert_level: AlertLevel | None = Query(default=None),
    confirmation_status: AlertConfirmationStatus | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: AuthenticatedUser = Depends(require_roles("A6", "A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> CapJsonFeedResponse:
    """Mengekspor feed peringatan dini standar OASIS CAP v1.2 dalam format JSON."""
    bundles = await _query_cap_alerts(
        db,
        alert_id=alert_id,
        das_id=das_id,
        nagari_id=nagari_id,
        alert_level=alert_level,
        confirmation_status=confirmation_status,
        active_only=active_only,
        limit=limit,
    )
    alerts_json = [
        build_cap_json_payload(alert=a, das_name=das_name, nagari_name=nagari_name)
        for a, das_name, nagari_name in bundles
    ]
    return CapJsonFeedResponse(
        generated_at=datetime.now(timezone.utc),
        total=len(alerts_json),
        alerts=alerts_json,
    )


@router.get("/cap.xml", status_code=status.HTTP_200_OK)
async def export_cap_xml(
    alert_id: int | None = Query(default=None),
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    alert_level: AlertLevel | None = Query(default=None),
    confirmation_status: AlertConfirmationStatus | None = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: AuthenticatedUser = Depends(require_roles("A6", "A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Mengekspor peringatan dini standar OASIS CAP v1.2 dalam format XML."""
    bundles = await _query_cap_alerts(
        db,
        alert_id=alert_id,
        das_id=das_id,
        nagari_id=nagari_id,
        alert_level=alert_level,
        confirmation_status=confirmation_status,
        active_only=active_only,
        limit=limit,
    )

    if alert_id is not None:
        alert, das_name, nagari_name = bundles[0]
        xml_doc = alert.cap_xml_payload or build_cap_xml_payload(
            alert=alert,
            das_name=das_name,
            nagari_name=nagari_name,
        )
        return Response(content=xml_doc, media_type="application/cap+xml; charset=utf-8")

    xml_items = [
        a.cap_xml_payload or build_cap_xml_payload(alert=a, das_name=d_name, nagari_name=n_name)
        for a, d_name, n_name in bundles
    ]
    return Response(
        content=build_cap_xml_feed(xml_items),
        media_type="application/cap+xml; charset=utf-8",
    )


@router.get("/cap/{alert_id}.xml", status_code=status.HTTP_200_OK)
async def export_single_cap_xml(
    alert_id: int,
    _current_user: AuthenticatedUser = Depends(require_roles("A6", "A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Mengekspor satu dokumen XML standar OASIS CAP v1.2 berdasarkan alert_id."""
    bundles = await _query_cap_alerts(db, alert_id=alert_id, limit=1)
    alert, das_name, nagari_name = bundles[0]
    xml_doc = alert.cap_xml_payload or build_cap_xml_payload(
        alert=alert,
        das_name=das_name,
        nagari_name=nagari_name,
    )
    return Response(content=xml_doc, media_type="application/cap+xml; charset=utf-8")


@router.get("/cap/{alert_id}.json", status_code=status.HTTP_200_OK)
async def export_single_cap_json(
    alert_id: int,
    _current_user: AuthenticatedUser = Depends(require_roles("A6", "A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Mengekspor satu objek JSON standar OASIS CAP v1.2 berdasarkan alert_id."""
    bundles = await _query_cap_alerts(db, alert_id=alert_id, limit=1)
    alert, das_name, nagari_name = bundles[0]
    return build_cap_json_payload(alert=alert, das_name=das_name, nagari_name=nagari_name)


@router.get(
    "/geojson",
    response_model=GeoJsonFeatureCollectionResponse,
    status_code=status.HTTP_200_OK,
)
async def export_geojson(
    layer: GeoJsonLayer = Query(default="all"),
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    _current_user: AuthenticatedUser = Depends(require_roles("A6", "A1", "A7")),
    db: AsyncSession = Depends(get_db),
) -> GeoJsonFeatureCollectionResponse:
    """Mengekspor FeatureCollection RFC 7946 untuk rute evakuasi, titik kumpul, stasiun sensor, dan aset kritis."""
    features: list[GeoJsonFeatureOut] = []

    if layer in ("all", "routes"):
        route_filters: list[Any] = [EvacuationRoute.is_active.is_(True)]
        if das_id:
            route_filters.append(Nagari.das_id == das_id)
        if nagari_id:
            route_filters.append(EvacuationRoute.nagari_id == nagari_id)

        route_rows = (
            await db.execute(
                select(EvacuationRoute, Nagari, AssemblyPoint.point_name)
                .join(Nagari, EvacuationRoute.nagari_id == Nagari.nagari_id)
                .join(
                    AssemblyPoint,
                    EvacuationRoute.assembly_point_id == AssemblyPoint.assembly_point_id,
                )
                .where(*route_filters)
                .order_by(EvacuationRoute.route_id.asc())
            )
        ).all()
        for r, nag, ap_name in route_rows:
            features.append(
                GeoJsonFeatureOut(
                    id=f"route-{r.route_id}",
                    properties={
                        "layer": "routes",
                        "route_id": r.route_id,
                        "route_name": r.route_name,
                        "nagari_id": r.nagari_id,
                        "nagari_name": nag.nagari_name,
                        "das_id": nag.das_id,
                        "assembly_point_id": r.assembly_point_id,
                        "assembly_point_name": ap_name,
                        "condition_status": r.condition_status,
                        "length_meters": float(r.length_meters)
                        if r.length_meters is not None
                        else None,
                        "estimated_minutes": r.estimated_minutes,
                        "version_no": r.version_no,
                    },
                    geometry=r.geojson_geom,
                )
            )

    if layer in ("all", "assembly_points"):
        ap_filters: list[Any] = [AssemblyPoint.is_active.is_(True)]
        if das_id:
            ap_filters.append(Nagari.das_id == das_id)
        if nagari_id:
            ap_filters.append(AssemblyPoint.nagari_id == nagari_id)

        ap_rows = (
            await db.execute(
                select(AssemblyPoint, Nagari)
                .join(Nagari, AssemblyPoint.nagari_id == Nagari.nagari_id)
                .where(*ap_filters)
                .order_by(AssemblyPoint.assembly_point_id.asc())
            )
        ).all()
        for ap, nag in ap_rows:
            features.append(
                GeoJsonFeatureOut(
                    id=f"assembly-point-{ap.assembly_point_id}",
                    properties={
                        "layer": "assembly_points",
                        "assembly_point_id": ap.assembly_point_id,
                        "point_name": ap.point_name,
                        "address_desc": ap.address_desc,
                        "capacity": ap.capacity,
                        "nagari_id": ap.nagari_id,
                        "nagari_name": nag.nagari_name,
                        "das_id": nag.das_id,
                    },
                    geometry={
                        "type": "Point",
                        "coordinates": [float(ap.longitude), float(ap.latitude)],
                    },
                )
            )

    if layer in ("all", "stations"):
        st_filters: list[Any] = [Station.is_active.is_(True)]
        if das_id:
            st_filters.append(Station.das_id == das_id)
        if nagari_id:
            st_filters.append(Station.nagari_id == nagari_id)

        st_rows = (
            await db.execute(
                select(Station, Nagari.nagari_name)
                .join(Nagari, Station.nagari_id == Nagari.nagari_id)
                .where(*st_filters)
                .order_by(Station.station_code.asc())
            )
        ).all()
        for st, nag_name in st_rows:
            features.append(
                GeoJsonFeatureOut(
                    id=f"station-{st.station_code}",
                    properties={
                        "layer": "stations",
                        "station_code": st.station_code,
                        "station_name": st.station_name,
                        "das_id": st.das_id,
                        "nagari_id": st.nagari_id,
                        "nagari_name": nag_name,
                        "position_zone": st.position_zone,
                        "health_status": st.health_status,
                        "battery_pct": st.battery_pct,
                    },
                    geometry={
                        "type": "Point",
                        "coordinates": [float(st.longitude), float(st.latitude)],
                    },
                )
            )

    if layer in ("all", "critical_assets"):
        asset_filters: list[Any] = [CriticalAsset.is_active.is_(True)]
        if das_id:
            asset_filters.append(Nagari.das_id == das_id)
        if nagari_id:
            asset_filters.append(CriticalAsset.nagari_id == nagari_id)

        asset_rows = (
            await db.execute(
                select(CriticalAsset, Nagari)
                .join(Nagari, CriticalAsset.nagari_id == Nagari.nagari_id)
                .where(*asset_filters)
                .order_by(CriticalAsset.asset_id.asc())
            )
        ).all()
        for asset, nag in asset_rows:
            features.append(
                GeoJsonFeatureOut(
                    id=f"critical-asset-{asset.asset_id}",
                    properties={
                        "layer": "critical_assets",
                        "asset_id": asset.asset_id,
                        "asset_name": asset.asset_name,
                        "asset_category": asset.asset_category,
                        "capacity": asset.capacity,
                        "nagari_id": asset.nagari_id,
                        "nagari_name": nag.nagari_name,
                        "das_id": nag.das_id,
                    },
                    geometry={
                        "type": "Point",
                        "coordinates": [float(asset.longitude), float(asset.latitude)],
                    },
                )
            )

    return GeoJsonFeatureCollectionResponse(
        generated_at=datetime.now(timezone.utc),
        layer=layer,
        das_id=das_id,
        nagari_id=nagari_id,
        total_features=len(features),
        features=features,
    )
