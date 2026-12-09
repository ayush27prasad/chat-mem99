import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api import router
from app.config import Settings
from app.database import init_db
from app.llm.anthropic_client import AnthropicLLM
from app.llm.base import LLMClient, LLMError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_db(app.state.settings.database_path)
    yield


async def llm_unavailable(request: Request, exc: LLMError) -> JSONResponse:
    logger.error("LLM call failed: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": f"The language model is unavailable: {exc}"},
    )


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="MyNaksh Memory Chat", lifespan=lifespan)
    app.state.settings = settings
    app.state.llm = llm or AnthropicLLM.from_settings(settings)
    app.add_exception_handler(LLMError, llm_unavailable)
    app.include_router(router)
    return app


app = create_app()
