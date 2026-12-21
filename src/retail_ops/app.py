import logging
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import DataError, SQLAlchemyError

from . import __version__
from .ai.api import router as ai_router
from .analytics.api import router as analytics_router
from .catalog.api import router as catalog_router
from .core.api import router as audit_router
from .core.body_limit import BodyLimitMiddleware
from .core.config import LOCAL_ENVIRONMENTS, get_settings
from .core.db import get_session_factory
from .core.errors import DomainError
from .core.logging import configure_logging
from .finance.api import router as finance_router
from .fiscal.api import router as fiscal_router
from .identity.api import router as identity_router
from .imports.api import router as imports_router
from .inventory.api import router as inventory_router
from .pos.api import router as pos_router
from .purchasing.api import router as purchasing_router
from .reporting.api import router as reporting_router
from .transfers.api import router as transfers_router

logger = logging.getLogger("retail_ops.http")

REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
STATIC = Path(__file__).resolve().parent / "static"
# the React app, built from web/ by `npm run build`
WEB_APP = STATIC / "app"
APP_HEADERS = {
    "content-security-policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; font-src 'self' data:; frame-ancestors 'none'"
    ),
    "x-content-type-options": "nosniff",
}
SCREEN_HEADERS = {
    # the browser asks again, so a new release never mixes old and new scripts
    "cache-control": "no-cache",
    "content-security-policy": "default-src 'self'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("application_started", extra={"environment": settings.environment})
    yield
    logger.info("application_stopped")


def create_app() -> FastAPI:
    local = get_settings().environment in LOCAL_ENVIRONMENTS
    app = FastAPI(
        title="retail-ops-core",
        version=__version__,
        summary="Inventory core for multi-branch retail operations",
        lifespan=lifespan,
        openapi_url="/openapi.json" if local else None,
    )

    app.include_router(identity_router)
    app.include_router(catalog_router)
    app.include_router(inventory_router)
    app.include_router(pos_router)
    app.include_router(fiscal_router)
    app.include_router(purchasing_router)
    app.include_router(transfers_router)
    app.include_router(reporting_router)
    app.include_router(audit_router)
    app.include_router(finance_router)
    app.include_router(analytics_router)
    app.include_router(imports_router)
    app.include_router(ai_router)

    app.mount("/ui", StaticFiles(directory=STATIC), name="ui")
    if WEB_APP.is_dir():
        app.mount("/app", StaticFiles(directory=WEB_APP, html=True), name="app")

    app.add_middleware(BodyLimitMiddleware)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/ui/till.html")

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id", "")
        if not REQUEST_ID.fullmatch(request_id):
            request_id = uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["x-request-id"] = request_id
        if request.url.path.startswith("/ui/"):
            response.headers.update(SCREEN_HEADERS)
        elif request.url.path.startswith("/app"):
            response.headers.update(APP_HEADERS)
        logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "user_id": getattr(request.state, "user_id", None),
            },
        )
        return response

    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "message": exc.message},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # the rejected value is left out, it can be a password or infinity
        detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.exception_handler(DataError)
    async def data_error_handler(request: Request, exc: DataError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": "invalid_request", "message": "a value cannot be stored"},
        )

    @app.get("/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready() -> JSONResponse:
        try:
            with get_session_factory()() as session:
                session.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            logger.error("readiness_failed", extra={"error": str(exc)})
            return JSONResponse(
                status_code=503, content={"status": "unavailable", "database": "down"}
            )
        return JSONResponse(content={"status": "ok", "database": "up"})

    return app


app = create_app()

