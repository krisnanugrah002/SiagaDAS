from fastapi import APIRouter

from app.api.v1.admin_master import (
    das_router,
    device_tokens_router,
    nagaris_router,
    sirens_admin_router,
    stations_router,
)
from app.api.v1.admin_thresholds_contacts import (
    emergency_contacts_router,
    thresholds_router,
)
from app.api.v1.admin_users import roles_router, users_router
from app.api.v1.alerts import router as alerts_router
from app.api.v1.assembly_points import router as assembly_points_router
from app.api.v1.audit_logs import router as audit_logs_router
from app.api.v1.auth import router as auth_router
from app.api.v1.critical_assets import router as critical_assets_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.deliveries import router as deliveries_router
from app.api.v1.drills import router as drills_router
from app.api.v1.evacuation_routes import router as evacuation_routes_router
from app.api.v1.interop import router as interop_router
from app.api.v1.public import router as public_router
from app.api.v1.readiness_reports import router as readiness_reports_router
from app.api.v1.residents import router as residents_router
from app.api.v1.sensors import router as sensors_router
from app.api.v1.sirens import das_sirens_router, sirens_rest_router
from app.api.v1.telemetry import router as telemetry_router
from app.api.v1.templates import router as templates_router
from app.api.v1.upstream_reports import router as upstream_reports_router
from app.api.v1.volunteer_assignments import router as volunteer_assignments_router

api_v1_router = APIRouter()
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(assembly_points_router)
api_v1_router.include_router(audit_logs_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(critical_assets_router)
api_v1_router.include_router(das_router)
api_v1_router.include_router(das_sirens_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(deliveries_router)
api_v1_router.include_router(device_tokens_router)
api_v1_router.include_router(drills_router)
api_v1_router.include_router(emergency_contacts_router)
api_v1_router.include_router(evacuation_routes_router)
api_v1_router.include_router(interop_router)
api_v1_router.include_router(nagaris_router)
api_v1_router.include_router(public_router)
api_v1_router.include_router(readiness_reports_router)
api_v1_router.include_router(residents_router)
api_v1_router.include_router(roles_router)
api_v1_router.include_router(sensors_router)
api_v1_router.include_router(sirens_admin_router)
api_v1_router.include_router(sirens_rest_router)
api_v1_router.include_router(stations_router)
api_v1_router.include_router(telemetry_router)
api_v1_router.include_router(templates_router)
api_v1_router.include_router(thresholds_router)
api_v1_router.include_router(upstream_reports_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(volunteer_assignments_router)
