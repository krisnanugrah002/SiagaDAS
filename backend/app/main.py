import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_v1_router
from app.api.v1.sirens import sirens_ws_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.db.session import check_db_connection
from app.services.alert_workflow import failsafe_worker_loop
from app.services.station_health import station_health_worker_loop


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
    """Mengelola lifecycle background worker kesehatan titik pantau dan auto fail-safe 90 detik."""
    health_task: asyncio.Task[None] | None = None
    failsafe_task: asyncio.Task[None] | None = None
    if settings.HEALTH_CHECK_INTERVAL_SECONDS > 0:
        health_task = asyncio.create_task(station_health_worker_loop())
    if settings.FAILSAFE_CHECK_INTERVAL_SECONDS > 0:
        failsafe_task = asyncio.create_task(failsafe_worker_loop())
    try:
        yield
    finally:
        for task in (health_task, failsafe_task):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


def create_application() -> FastAPI:
    """Membuat dan mengonfigurasi instance aplikasi FastAPI SiagaDAS."""
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Core Backend System SiagaDAS — Sistem Mitigasi Risiko Banjir Bandang "
            "Terpadu (REST API, Validasi Multi-Sensor, WebSocket Hub Sirine, dan Layanan Publik)."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    application.include_router(sirens_ws_router, prefix="/ws/v1")

    @application.get("/health", tags=["Sistem"])
    async def health_check() -> JSONResponse:
        """Memeriksa status layanan API dan koneksi database PostgreSQL."""
        db_ok = False
        try:
            db_ok = await check_db_connection()
        except Exception:
            db_ok = False

        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(
            status_code=http_status,
            content={
                "status": "ok" if db_ok else "degraded",
                "service": settings.APP_NAME,
                "version": settings.APP_VERSION,
                "database": "connected" if db_ok else "disconnected",
            },
        )

    @application.get(f"{settings.API_V1_PREFIX}/health", tags=["Sistem"])
    async def api_v1_health_check() -> JSONResponse:
        """Alias health check di bawah prefix /api/v1."""
        return await health_check()

    return application


app = create_application()
