"""Security and structured request logging middleware."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from sage.core.settings import settings

logger = logging.getLogger(__name__)


class SecurityMiddleware(BaseHTTPMiddleware):
    """Security middleware for request validation"""

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.rate_limit_storage = {}
        self.max_requests = settings.rate_limit_max_requests
        self.window_seconds = settings.rate_limit_window_seconds

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        client_ip = request.client.host if request.client else "unknown"

        # Rate limiting
        if not self._check_rate_limit(client_ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后重试"}
            )

        # Request ID for tracing
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        request.state.request_id = request_id

        # Security headers
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response

    def _check_rate_limit(self, client_ip: str) -> bool:
        """Check if client exceeds rate limit"""
        now = time.time()
        window_start = now - self.window_seconds

        # Clean old entries
        self.rate_limit_storage = {
            ip: times for ip, times in self.rate_limit_storage.items()
            if times[-1] > window_start
        }

        # Get or create client's request times
        if client_ip not in self.rate_limit_storage:
            self.rate_limit_storage[client_ip] = []

        # Remove old requests outside window
        self.rate_limit_storage[client_ip] = [
            t for t in self.rate_limit_storage[client_ip]
            if t > window_start
        ]

        # Check limit
        if len(self.rate_limit_storage[client_ip]) >= self.max_requests:
            return False

        # Add current request
        self.rate_limit_storage[client_ip].append(now)
        return True


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for request/response logging"""

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.log_requests = settings.log_requests

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not self.log_requests:
            return await call_next(request)

        started = time.perf_counter()
        request_id = getattr(request.state, "request_id", None) or str(uuid.uuid4())
        request.state.request_id = request_id
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration_ms = int((time.perf_counter() - started) * 1000)
            source = getattr(request.state, "principal_source", None)
            if source is None:
                source = "mcp" if request.url.path.startswith("/mcp") else "anonymous"
            logger.info(
                "request completed request_id=%s method=%s path=%s status=%d "
                "duration_ms=%d source=%s user_id=%s agent_id=%s",
                request_id,
                request.method,
                request.url.path,
                status_code,
                duration_ms,
                source,
                getattr(request.state, "principal_user_id", "-"),
                getattr(request.state, "principal_agent_id", "-"),
            )
