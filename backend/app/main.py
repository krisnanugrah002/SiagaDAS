from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.db.session import check_db_connection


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
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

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
