from fastapi import FastAPI

from app.config import Settings
from app.llm.base import LLMClient
from app.main import create_app as create_chat_app
from web.access import AccessCodeMiddleware
from web.rate_limit import ChatRateLimiter, ChatRateLimitMiddleware
from web.routes import router
from web.settings import WebSettings


def create_app(
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    web_settings: WebSettings | None = None,
) -> FastAPI:
    web_settings = web_settings or WebSettings()
    app = create_chat_app(settings, llm)
    app.add_middleware(
        ChatRateLimitMiddleware,
        limiter=ChatRateLimiter(
            per_ip_per_minute=web_settings.ip_requests_per_minute,
            per_user_per_minute=web_settings.user_requests_per_minute,
            per_day=web_settings.daily_request_cap,
        ),
        ip_header=web_settings.client_ip_header,
    )
    if web_settings.access_code:
        app.add_middleware(
            AccessCodeMiddleware,
            code=web_settings.access_code,
            attempts_per_minute=web_settings.access_attempts_per_minute,
            ip_header=web_settings.client_ip_header,
        )
    app.include_router(router)
    return app


app = create_app()
