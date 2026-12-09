import math
import secrets
import time
from collections.abc import Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from web.rate_limit import SlidingWindow, client_ip

ACCESS_CODE_HEADER = "x-access-code"
_OPEN_PATHS = frozenset({"/", "/health"})
_MINUTE = 60.0


class AccessCodeMiddleware(BaseHTTPMiddleware):
    """Asks for a shared code on everything except the page itself and the health check."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        code: str,
        attempts_per_minute: int,
        ip_header: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(app)
        self._code = code.encode()
        self._ip_header = ip_header
        self._wrong_codes = SlidingWindow(attempts_per_minute, _MINUTE, clock)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in _OPEN_PATHS:
            return await call_next(request)

        ip = client_ip(request, self._ip_header)
        wait = self._wrong_codes.wait_time(ip)
        if wait > 0:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many wrong codes. Please wait a minute."},
                headers={"Retry-After": str(math.ceil(wait))},
            )

        given = request.headers.get(ACCESS_CODE_HEADER, "")
        if secrets.compare_digest(given.encode(), self._code):
            return await call_next(request)
        if given:
            self._wrong_codes.record(ip)
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Enter the access code to continue."},
        )
