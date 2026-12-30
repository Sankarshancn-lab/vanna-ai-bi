"""API entry point for MetricLoom BI."""

from fastapi import FastAPI, Response, status

from api.analyst import router as analyst_router
from api.overview import router as overview_router
from api.readiness import get_dependency_checks
from api.schemas import HealthResponse, ReadinessResponse
from config.settings import APP_NAME, APP_VERSION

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

app.include_router(analyst_router)
app.include_router(overview_router)
