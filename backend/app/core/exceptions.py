"""Centralized domain exceptions and FastAPI error handlers."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

logger = get_logger("predictiq.exceptions")


class PredictIQException(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        error_code: str = "BAD_REQUEST",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}


class NotFoundError(PredictIQException):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message, status_code=404, error_code="NOT_FOUND", details=details)


class ValidationError(PredictIQException):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(
            message, status_code=422, error_code="VALIDATION_ERROR", details=details
        )


class UnauthorizedError(PredictIQException):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message, status_code=401, error_code="UNAUTHORIZED")


class ForbiddenError(PredictIQException):
    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(message, status_code=403, error_code="FORBIDDEN")


class RateLimitError(PredictIQException):
    def __init__(self, message: str = "Too many authentication attempts. Try again later.") -> None:
        super().__init__(message, status_code=429, error_code="RATE_LIMITED")


class StorageError(PredictIQException):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=500, error_code="STORAGE_ERROR")


class ModelNotReadyError(PredictIQException):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=409, error_code="MODEL_NOT_READY")


def _error_payload(
    detail: Any, error_code: str, extra: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "detail": detail,
        "error_code": error_code,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        payload["metadata"] = extra
    return payload


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(PredictIQException)
    async def predictiq_exception_handler(
        request: Request, exc: PredictIQException
    ) -> JSONResponse:
        logger.warning(
            "Domain exception",
            extra={
                "path": str(request.url.path),
                "error_code": exc.error_code,
                "status_code": exc.status_code,
                "detail": exc.message,
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.message, exc.error_code, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "Invalid request payload or parameters.",
                "REQUEST_VALIDATION_ERROR",
                {"errors": exc.errors()},
            ),
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        request: Request, exc: HTTPException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.detail, f"HTTP_{exc.status_code}"),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled server exception",
            extra={"path": str(request.url.path), "error": str(exc)},
        )
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                "An unexpected internal error occurred.",
                "INTERNAL_SERVER_ERROR",
            ),
        )
