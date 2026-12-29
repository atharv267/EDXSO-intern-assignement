import logging
import re
import time
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.logging import request_id_ctx, user_id_ctx
from app.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = logging.getLogger(__name__)

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class RequestContextAndSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming_id if _SAFE_REQUEST_ID.match(incoming_id) else str(uuid4())
        req_token = request_id_ctx.set(req_id)
        usr_token = user_id_ctx.set("")
        start = time.perf_counter()

        try:
            response = await call_next(request)
        finally:
            duration = time.perf_counter() - start
            request_id_ctx.reset(req_token)
            user_id_ctx.reset(usr_token)

        route_obj = request.scope.get("route")
        route_path = getattr(route_obj, "path", "unmatched")
        if route_path != "/metrics":
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                route=route_path,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                route=route_path,
            ).observe(duration)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers.setdefault("Cache-Control", "no-store")
        return response
