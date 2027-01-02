"""API entry point for MetricLoom BI."""

import sqlite3

from config.settings import APP_NAME, APP_VERSION
from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError

from api.analyst import router as analyst_router
from api.audit_middleware import security_audit
from api.auth.routes import (
    auth_error_response,
    require_analyst_query,
    require_workspace_user,
)
from api.auth.routes import router as auth_router
from api.auth.security import AuthError
from api.dataset import router as dataset_router
from api.dataset_library import router as dataset_library_router
from api.dataset_mapping import router as dataset_mapping_router
from api.explorer import router as explorer_router
from api.overview import router as overview_router
from api.predictive import router as predictive_router
from api.readiness import get_dependency_checks
from api.reports import router as reports_router
from api.schemas import HealthResponse, ReadinessResponse

app = FastAPI(
    title=f"{APP_NAME} API",
    version=APP_VERSION,
    description="AI-powered business intelligence API.",
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.get("/api/v1/health", tags=["System"])
def health() -> HealthResponse:
    """Confirm that the API process is responding."""

    return HealthResponse(
        status="ok",
        application=APP_NAME,
        version=APP_VERSION,
    )


@app.get(
    "/api/v1/readiness",
    tags=["System"],
    responses={
        503: {
            "model": ReadinessResponse,
            "description": "Required dependencies are unavailable.",
        }
    },
)
def readiness(response: Response) -> ReadinessResponse:
    """Check availability of required application dependencies."""

    checks = get_dependency_checks()
    ready = all(checks.model_dump().values())

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if ready else "not_ready",
        checks=checks,
    )


@app.exception_handler(AuthError)
async def handle_auth_error(_request: Request, error: AuthError):
    return auth_error_response(error)


@app.exception_handler(sqlite3.Error)
async def handle_storage_error(_request: Request, _error: sqlite3.Error):
    return auth_error_response(
        AuthError(503, "storage_unavailable", "Database operation unavailable.")
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError):
    if request.url.path.startswith("/api/v1/auth/"):
        # Never echo credential-bearing request input in validation responses.
        return auth_error_response(
            AuthError(422, "invalid_request", "Invalid authentication request.")
        )
    return await request_validation_exception_handler(request, error)


@app.middleware("http")
async def no_store_private_data(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(
        ("/api/v1/auth/", "/api/v1/analyst/", "/api/v1/analytics/", "/api/v1/reports")
    ):
        response.headers["Cache-Control"] = "no-store"
    return response


app.middleware("http")(security_audit)

app.include_router(auth_router)
app.include_router(analyst_router, dependencies=[Depends(require_analyst_query)])
app.include_router(overview_router, dependencies=[Depends(require_workspace_user)])

app.include_router(explorer_router, dependencies=[Depends(require_workspace_user)])
app.include_router(predictive_router, dependencies=[Depends(require_workspace_user)])
app.include_router(dataset_router, dependencies=[Depends(require_workspace_user)])
app.include_router(dataset_library_router)
app.include_router(dataset_mapping_router)
app.include_router(reports_router)
