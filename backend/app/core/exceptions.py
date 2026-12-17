from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

WIB = timezone(timedelta(hours=7))


def current_wib_timestamp() -> str:
    """Mengembalikan waktu saat ini dalam format ISO-8601 WIB (+07:00)."""
    return datetime.now(WIB).isoformat(timespec="seconds")


def build_error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Menyusun struktur error standar sesuai kontrak integrasi SiagaDAS."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
            "timestamp": current_wib_timestamp(),
        }
    }


class SiagaDASException(Exception):
    """Exception dasar domain SiagaDAS dengan kode error terstandar."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """Mendaftarkan handler error global agar format respons selalu seragam."""

    @app.exception_handler(SiagaDASException)
    async def siagadas_exception_handler(
        _request: Request, exc: SiagaDASException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=build_error_payload(
                code="VALIDATION_ERROR",
                message="Format JSON tidak valid atau nilai di luar rentang yang diizinkan.",
                details={"errors": jsonable_encoder(exc.errors())},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_map = {
            400: "VALIDATION_ERROR",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "DUPLICATE_RECORD",
            429: "RATE_LIMITED",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=build_error_payload(
                code=code_map.get(exc.status_code, "INTERNAL_ERROR"),
                message=str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload(
                code="INTERNAL_ERROR",
                message="Terjadi kesalahan internal pada server SiagaDAS.",
            ),
        )
