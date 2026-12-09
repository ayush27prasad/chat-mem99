from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from tests.fakes import FakeLLM
from web.main import create_app
from web.settings import WebSettings

WebClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_web_client(tmp_path: Path, llm: FakeLLM) -> Iterator[WebClientFactory]:
    with ExitStack() as stack:

        def build(**limits: int | str) -> TestClient:
            settings = Settings(
                _env_file=None,
                database_path=tmp_path / "chat.db",
                history_turns=2,
                summary_batch_turns=2,
            )
            web_settings = WebSettings(_env_file=None, **limits)
            return stack.enter_context(TestClient(create_app(settings, llm, web_settings)))

        yield build


@pytest.fixture
def web_client(make_web_client: WebClientFactory) -> TestClient:
    return make_web_client()
