"""PostgreSQL application entry point. Run one worker for local camera sessions."""
import logging

import psycopg
from fastapi import FastAPI, Request
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.config import PROJECT_ROOT
from backend.database.postgres_connection import DatabaseNotConfigured
from backend.api.health import router as health_router
from backend.api.session_pg import router as session_router
from backend.api.video_pg import router as video_router
from backend.detection_api import router as detection_router
from backend.api.detection_history_pg import router as history_router
from backend.api.alert_pg import router as alert_router
from backend.api.evidence_pg import router as evidence_router
from backend.api.auth import router as auth_router
from backend.middleware import SecurityMiddleware
from backend.security import security_settings

logger = logging.getLogger("uav.backend")
settings = security_settings()
app = FastAPI(
    title="UAV Weapon Detection API",
    description="Backend quan ly phien giam sat, bang chung va canh bao. Webcam mo phong UAV.",
    version="2.0.0",
    docs_url="/docs" if settings.api_docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.api_docs else None,
)
app.add_middleware(SecurityMiddleware)


async def database_unavailable(request: Request, error: Exception):
    logger.warning("Database unavailable type=%s request_id=%s",
                   type(error).__name__, getattr(request.state, "request_id", "unknown"))
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable. Check configuration and PostgreSQL service.",
                 "request_id": getattr(request.state, "request_id", None)},
    )


for error_type in (DatabaseNotConfigured, psycopg.OperationalError, psycopg.InterfaceError,
                   psycopg.errors.UndefinedTable, psycopg.errors.UndefinedColumn):
    app.add_exception_handler(error_type, database_unavailable)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception):
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error("Unhandled request error request_id=%s", request_id, exc_info=error)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. See server log.", "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


for router in (health_router, session_router, video_router, detection_router,
               history_router, alert_router, evidence_router, auth_router):
    app.include_router(router)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/web/", status_code=303)


@app.get("/login", include_in_schema=False)
def login_page():
    return FileResponse(PROJECT_ROOT / "frontend/login.html")

app.mount("/web", StaticFiles(directory=str(PROJECT_ROOT / "frontend"), html=True), name="frontend")


def authenticated_openapi():
    if app.openapi_schema is None:
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["CSRFToken"] = {
            "type": "apiKey", "in": "header", "name": "X-CSRF-Token",
            "description": "Sign in on /login first, GET /auth/me, then enter csrf_token here.",
        }
        for path, operations in schema["paths"].items():
            for method, operation in operations.items():
                if method in {"post", "put", "patch", "delete"} and path != "/auth/login":
                    operation["security"] = [{"CSRFToken": []}]
        app.openapi_schema = schema
    return app.openapi_schema


app.openapi = authenticated_openapi
