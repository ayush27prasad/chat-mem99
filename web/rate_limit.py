import json
import math
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

_MINUTE = 60.0
_DAY = 86_400.0
_MAX_TRACKED_KEYS = 10_000


class RateLimitExceeded(Exception):
    def __init__(self, reason: str, retry_after: float) -> None:
        super().__init__(reason)
        self.retry_after = retry_after


class SlidingWindow:
    """Allows at most `limit` requests per key in any `window` seconds."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float]) -> None:
        self._limit = limit
        self._window = window
        self._clock = clock
        self._hits: defaultdict[str, deque[float]] = defaultdict(deque)

    def wait_time(self, key: str) -> float:
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] >= self._window:
            hits.popleft()
        if len(hits) < self._limit:
            return 0.0
        return self._window - (now - hits[0])

    def record(self, key: str) -> None:
        now = self._clock()
        self._hits[key].append(now)
        if len(self._hits) > _MAX_TRACKED_KEYS:
            self._forget_idle_keys(now)

    def _forget_idle_keys(self, now: float) -> None:
        idle = [
            key for key, hits in self._hits.items() if not hits or now - hits[-1] >= self._window
        ]
        for key in idle:
            del self._hits[key]


class ChatRateLimiter:
    """Three limits on chat requests: per client IP, per user id, and for the whole service."""

    def __init__(
        self,
        *,
        per_ip_per_minute: int,
        per_user_per_minute: int,
        per_day: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._service = SlidingWindow(per_day, _DAY, clock)
        self._ips = SlidingWindow(per_ip_per_minute, _MINUTE, clock)
        self._users = SlidingWindow(per_user_per_minute, _MINUTE, clock)

    def admit(self, *, ip: str, user_id: str) -> None:
        checks = [
            (self._service, "service", "The service has reached its daily message limit."),
            (self._ips, ip, "Too many messages from this network. Please slow down."),
            (self._users, user_id, "Too many messages. Please slow down."),
        ]
        for window, key, reason in checks:
            wait = window.wait_time(key)
            if wait > 0:
                raise RateLimitExceeded(reason, wait)
        for window, key, _ in checks:
            window.record(key)


class ChatRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, *, limiter: ChatRateLimiter, ip_header: str) -> None:
        super().__init__(app)
        self._limiter = limiter
        self._ip_header = ip_header

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "POST" and request.url.path == "/chat":
            user_id = _user_id(await request.body())
            if user_id:
                try:
                    self._limiter.admit(ip=self._client_ip(request), user_id=user_id)
                except RateLimitExceeded as exc:
                    return JSONResponse(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        content={"detail": str(exc)},
                        headers={"Retry-After": str(math.ceil(exc.retry_after))},
                    )
        return await call_next(request)

    def _client_ip(self, request: Request) -> str:
        forwarded = request.headers.get(self._ip_header, "").strip()
        if forwarded:
            return forwarded
        return request.client.host if request.client else "unknown"


def _user_id(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    user_id = payload.get("user_id") if isinstance(payload, dict) else None
    return user_id.strip() if isinstance(user_id, str) and user_id.strip() else None
