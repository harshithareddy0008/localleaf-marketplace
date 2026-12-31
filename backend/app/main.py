"""LocalLeaf API application."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.config import Settings
from app.errors import AppError
from app.logging_config import configure_logging, secret_parts
from app.providers.nominatim import NominatimClient
from app.providers.overpass import OverpassClient
from app.routes.api import router
from app.schemas import ErrorDetail, ErrorResponse
from app.services.limits import VisitorLimiter
from app.services.search import SearchService

logger = logging.getLogger("localleaf.api")


def create_app(
    settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level, secret_parts(settings.overpass_url.get_secret_value()))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            headers={"User-Agent": settings.user_agent}, transport=transport
        ) as client:
            app.state.search_service = SearchService(
                settings, NominatimClient(client, settings), OverpassClient(client, settings)
            )
            yield

    app = FastAPI(
        title="LocalLeaf API",
        summary="Live local business discovery",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.trusted_proxy_hops = settings.trusted_proxy_hops
    app.state.visitor_limiter = VisitorLimiter(settings.visitor_searches_per_minute)
    app.middleware("http")(_handle_request)
    # Added last so that error responses also carry CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        expose_headers=["Retry-After"],
    )
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.include_router(router)
    return app


async def _handle_request(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Log each request without its query string and contain unexpected failures."""
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled error")
        response = _error(500, ErrorDetail(code="internal_error", message="Something went wrong."))
    logger.info(
        "request",
        extra={
            "fields": {
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000),
            }
        },
    )
    return response


def _error(status: int, detail: ErrorDetail) -> JSONResponse:
    headers = {"Retry-After": str(detail.retry_after)} if detail.retry_after else None
    return JSONResponse(ErrorResponse(error=detail).model_dump(), status, headers)


async def _app_error(_: Request, exc: AppError) -> JSONResponse:
    return _error(
        exc.status, ErrorDetail(code=exc.code, message=exc.message, retry_after=exc.retry_after)
    )


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = {
        ".".join(str(part) for part in error["loc"][1:]) or "request": error["msg"]
        for error in exc.errors()
    }
    return _error(
        422,
        ErrorDetail(code="invalid_request", message="Check the search details.", fields=fields),
    )


async def _http_error(_: Request, exc: HTTPException) -> JSONResponse:
    return _error(exc.status_code, ErrorDetail(code="http_error", message=str(exc.detail)))


app = create_app()
