"""Security middleware for request validation and protection"""
import logging
import time
import uuid
from typing import Callable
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

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = request.client.host if request.client else "unknown"

        # Rate limiting
        if not self._check_rate_limit(client_ip):
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后重试"}
            )

        # Request ID for tracing
        request_id = str(uuid.uuid4())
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

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if not self.log_requests:
            return await call_next(request)

        start_time = time.time()

        # Log request
        logger.info("%s %s", request.method, request.url.path)

        response = await call_next(request)

        # Log response
        duration = int((time.time() - start_time) * 1000)
        logger.info("%s %s - %s (%dms)", request.method, request.url.path,
                     response.status_code, duration)

        return response