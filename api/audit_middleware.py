"""Capture known API outcomes without reading headers, payloads or results."""

import logging
import sqlite3
import time
import uuid

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from api.audit import ACTIONS, AuditStore, outcome_for

logger = logging.getLogger(__name__)


async def security_audit(request: Request, call_next):
    request_id = str(uuid.uuid4())
    started = time.monotonic()
    response = None
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        if request.url.path.startswith("/api/v1/"):
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Request-ID"] = request_id
        return response
    finally:
        route = request.scope.get("route")
        event = ACTIONS.get((request.method, getattr(route, "path", None)))
        if event:
            # For high-volume read operations, retain only failed outcomes.
            # Report reads and admin reads still count as security events.
            if not (event.startswith("analytics.") and 200 <= status < 300):
                elapsed = min(86_400_000, int((time.monotonic() - started) * 1000))
                identity_path = getattr(request.state, "audit_identity_path", None)
                actor_id = getattr(request.state, "audit_actor_id", None)
                try:
                    if identity_path is None:
                        raise ValueError("No verified identity store context.")

                    def persist():
                        AuditStore(identity_path).record(
                            event, request_id, actor_id, status, elapsed
                        )

                    await run_in_threadpool(persist)
                except (sqlite3.Error, OSError, ValueError):
                    # The HTTP operation may already have committed. Do not mask
                    # its outcome or imply that it was rolled back.
                    logger.warning(
                        "Audit persistence unavailable; event=%s outcome=%s "
                        "status=%d request_id=%s",
                        event,
                        outcome_for(status),
                        status,
                        request_id,
                    )
