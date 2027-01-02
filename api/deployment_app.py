"""Serve the built SPA and the existing API from a single local origin."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles

SPA_ROUTES = (
    "/",
    "/login",
    "/profile",
    "/explorer",
    "/predictive",
    "/reports",
    "/dataset",
    "/analyst",
    "/admin/users",
)
DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def create_app(core: FastAPI, dist: Path = DIST) -> FastAPI:
    dist = dist.resolve()
    if not (dist / "index.html").is_file() or not (dist / "assets").is_dir():
        raise RuntimeError("Production frontend build is missing.")
    deployment = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    deployment.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
    )

    @deployment.middleware("http")
    async def response_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith("/api/"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "frame-ancestors 'none'; object-src 'none'; base-uri 'self'",
            )
        return response

    def index():
        return FileResponse(
            dist / "index.html",
            media_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )

    for path in SPA_ROUTES:
        deployment.add_api_route(
            path, index, methods=["GET", "HEAD"], include_in_schema=False
        )
    deployment.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    # Only established frontend routes can render the index. All other paths,
    # including unknown API paths, retain the original backend's responses.
    deployment.mount("/", core)
    return deployment


def __getattr__(name: str):
    # Keep native development imports/test collection independent of dist.
    if name == "app":
        from api.main import app as core

        return create_app(core)
    raise AttributeError(name)
