from collections.abc import Callable, Iterator
from contextlib import ExitStack
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.memory.models import MemoryCandidate, MemoryCategory
from tests.fakes import FakeLLM

Chat = Callable[..., dict]
ClientFactory = Callable[..., TestClient]

CAREER_GOAL = MemoryCandidate(
    key="career_goal",
    category=MemoryCategory.GOAL,
    content="Plans to switch jobs in 2027.",
    keywords=["career", "job", "work", "profession", "switch"],
    importance=5,
    expires_on=None,
)
LANGUAGE_PREFERENCE = MemoryCandidate(
    key="language_preference",
    category=MemoryCategory.PREFERENCE,
    content="Prefers advice in Hindi.",
    keywords=["language", "hindi"],
    importance=5,
    expires_on=None,
)
CRICKET_INTEREST = MemoryCandidate(
    key="cricket_interest",
    category=MemoryCategory.INTEREST,
    content="Loves playing cricket on weekends.",
    keywords=["cricket", "sport", "hobby", "weekend"],
    importance=3,
    expires_on=None,
)
INTERVIEW = MemoryCandidate(
    key="upcoming_interview",
    category=MemoryCategory.GOAL,
    content="Has a job interview coming up.",
    keywords=["interview", "job", "career"],
    importance=4,
    expires_on=None,
)


def send(
    client: TestClient, message: str, *, user: str = "user-1", session: str = "session-1"
) -> dict:
    response = client.post(
        "/chat", json={"user_id": user, "session_id": session, "message": message}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def make_client(tmp_path: Path, llm: FakeLLM) -> Iterator[ClientFactory]:
    with ExitStack() as stack:

        def build(**overrides: int) -> TestClient:
            settings = Settings(
                _env_file=None,
                database_path=tmp_path / "chat.db",
                **{"history_turns": 2, "summary_batch_turns": 2, **overrides},
            )
            return stack.enter_context(TestClient(create_app(settings, llm)))

        yield build


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    return make_client()


@pytest.fixture
def chat(client: TestClient) -> Chat:
    return partial(send, client)
