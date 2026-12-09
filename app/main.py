from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import router
from app.config import Settings
from app.database import init_db
from app.llm.anthropic_client import AnthropicLLM
from app.llm.base import LLMClient


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_db(app.state.settings.database_path)
    yield


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="MyNaksh Memory Chat", lifespan=lifespan)
    app.state.settings = settings
    app.state.llm = llm or AnthropicLLM.from_settings(settings)
    app.include_router(router)
    return app


app = create_app()
