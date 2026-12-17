from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.auth import router as auth_router
from app.api.v1.deliveries import router as deliveries_router
from app.api.v1.sensors import router as sensors_router
from app.api.v1.sirens import das_sirens_router, sirens_rest_router
from app.api.v1.telemetry import router as telemetry_router
from app.api.v1.templates import router as templates_router
from app.api.v1.upstream_reports import router as upstream_reports_router

api_v1_router = APIRouter()
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(das_sirens_router)
api_v1_router.include_router(deliveries_router)
api_v1_router.include_router(sensors_router)
api_v1_router.include_router(sirens_rest_router)
api_v1_router.include_router(telemetry_router)
api_v1_router.include_router(templates_router)
api_v1_router.include_router(upstream_reports_router)
