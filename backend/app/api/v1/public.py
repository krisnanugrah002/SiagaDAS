from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import and_, case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import (
    Alert,
    AssemblyPoint,
    Das,
    EmergencyContact,
    EvacuationRoute,
    Nagari,
)
from app.schemas.evacuation import (
    PublicActiveAlertOut,
    PublicAssemblyPointOut,
    PublicEvacuationRouteOut,
    PublicHotlineOut,
    PublicNagariInfoResponse,
    build_gmaps_dir_url,
    build_gmaps_search_url,
)

router = APIRouter(prefix="/public", tags=["Halaman Publik Warga"])

PUBLIC_VALIDATED_ALERT_STATUSES: tuple[str, ...] = (
    "AUTO_SENT",
    "CONFIRMED",
    "FAILSAFE_SENT",
)


def _format_public_alert_message(alert: Alert, nagari_name: str) -> str:
    """Menyusun pesan peringatan ringkas yang aman dan jelas untuk warga."""
    if isinstance(alert.validation_summary, dict):
        explicit_msg = alert.validation_summary.get("message") or alert.validation_summary.get(
            "manual_reason"
        )
        if explicit_msg:
            return str(explicit_msg)
    if alert.alert_level == "AWAS":
        return f"Status AWAS di {nagari_name}. Banjir bandang mengancam, segera evakuasi ke titik kumpul aman."
    if alert.alert_level == "SIAGA":
        return f"Status SIAGA di {nagari_name}. Tinggi muka air meningkat, bersiap evakuasi ke titik kumpul aman."
    return f"Status WASPADA di {nagari_name}. Pantau perkembangan cuaca dan debit sungai secara berkala."


@router.get(
    "/nagari/{nagari_slug}",
    response_model=PublicNagariInfoResponse,
    status_code=status.HTTP_200_OK,
)
async def get_public_nagari_info(
    nagari_slug: str,
    db: AsyncSession = Depends(get_db),
) -> PublicNagariInfoResponse:
    """Endpoint publik tanpa login untuk halaman evakuasi warga (/publik/{nagari_slug})."""
    normalized_slug = nagari_slug.strip().lower()
    row = (
        await db.execute(
            select(Nagari, Das)
            .join(Das, Nagari.das_id == Das.das_id)
            .where(Nagari.slug == normalized_slug, Nagari.is_active.is_(True))
        )
    ).first()
    if row is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Informasi publik untuk nagari '{nagari_slug}' tidak ditemukan.",
            details={"nagari_slug": nagari_slug},
        )
    nagari, das = row[0], row[1]

    severity_rank = case(
        (Alert.alert_level == "AWAS", 3),
        (Alert.alert_level == "SIAGA", 2),
        (Alert.alert_level == "WASPADA", 1),
        else_=0,
    )
    active_alert_row = (
        await db.execute(
            select(Alert)
            .where(
                Alert.resolved_at.is_(None),
                Alert.is_false_alarm.is_(False),
                Alert.confirmation_status.in_(PUBLIC_VALIDATED_ALERT_STATUSES),
                or_(
                    Alert.nagari_id == nagari.nagari_id,
                    and_(Alert.nagari_id.is_(None), Alert.das_id == nagari.das_id),
                ),
            )
            .order_by(severity_rank.desc(), Alert.triggered_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    active_alert_out: PublicActiveAlertOut | None = None
    current_status = "NORMAL"
    if active_alert_row is not None:
        current_status = active_alert_row.alert_level
        active_alert_out = PublicActiveAlertOut(
            alert_id=active_alert_row.alert_id,
            alert_level=active_alert_row.alert_level,
            is_false_alarm=active_alert_row.is_false_alarm,
            message=_format_public_alert_message(active_alert_row, nagari.nagari_name),
            triggered_at=active_alert_row.triggered_at,
        )

    ap_rows = (
        await db.execute(
            select(AssemblyPoint)
            .where(
                AssemblyPoint.nagari_id == nagari.nagari_id,
                AssemblyPoint.is_active.is_(True),
            )
            .order_by(AssemblyPoint.assembly_point_id.asc())
        )
    ).scalars().all()
    assembly_points = [
        PublicAssemblyPointOut(
            assembly_point_id=ap.assembly_point_id,
            point_name=ap.point_name,
            address_desc=ap.address_desc,
            latitude=float(ap.latitude),
            longitude=float(ap.longitude),
            capacity=ap.capacity,
            gmaps_search_url=build_gmaps_search_url(float(ap.latitude), float(ap.longitude)),
            gmaps_dir_url=build_gmaps_dir_url(float(ap.latitude), float(ap.longitude)),
        )
        for ap in ap_rows
    ]

    route_rows = (
        await db.execute(
            select(EvacuationRoute)
            .where(
                EvacuationRoute.nagari_id == nagari.nagari_id,
                EvacuationRoute.is_active.is_(True),
            )
            .order_by(EvacuationRoute.route_id.asc())
        )
    ).scalars().all()
    evacuation_routes = [
        PublicEvacuationRouteOut(
            route_id=r.route_id,
            route_name=r.route_name,
            condition_status=r.condition_status,  # type: ignore[arg-type]
            estimated_minutes=r.estimated_minutes,
            geojson_geom=r.geojson_geom,
        )
        for r in route_rows
    ]

    hotline_rows = (
        await db.execute(
            select(EmergencyContact)
            .where(
                EmergencyContact.is_active.is_(True),
                or_(
                    EmergencyContact.nagari_id == nagari.nagari_id,
                    and_(
                        EmergencyContact.nagari_id.is_(None),
                        EmergencyContact.das_id == nagari.das_id,
                    ),
                    and_(
                        EmergencyContact.nagari_id.is_(None),
                        EmergencyContact.das_id.is_(None),
                    ),
                ),
            )
            .order_by(EmergencyContact.display_order.asc(), EmergencyContact.contact_id.asc())
        )
    ).scalars().all()
    hotlines = [
        PublicHotlineOut(
            label=h.label,
            phone_number=h.phone_number,
            category=h.category,
        )
        for h in hotline_rows
    ]

    return PublicNagariInfoResponse(
        nagari_id=nagari.nagari_id,
        nagari_name=nagari.nagari_name,
        das_name=das.das_name,
        current_status=current_status,
        active_alert=active_alert_out,
        assembly_points=assembly_points,
        evacuation_routes=evacuation_routes,
        hotlines=hotlines,
        updated_at=datetime.now(timezone.utc),
    )
