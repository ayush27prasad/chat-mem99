from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.memory.models import MemoryCandidate, MemoryCategory
from tests.fakes import FakeLLM

Chat = Callable[..., dict]

CAREER_GOAL = MemoryCandidate(
    key="career_goal",
    category=MemoryCategory.GOAL,
    content="Plans to switch jobs in 2027.",
    keywords=["career", "job", "work", "profession", "switch"],
)
LANGUAGE_PREFERENCE = MemoryCandidate(
    key="language_preference",
    category=MemoryCategory.PREFERENCE,
    content="Prefers advice in Hindi.",
    keywords=["language", "hindi"],
)
CRICKET_INTEREST = MemoryCandidate(
    key="cricket_interest",
    category=MemoryCategory.INTEREST,
    content="Loves playing cricket on weekends.",
    keywords=["cricket", "sport", "hobby", "weekend"],
)


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(tmp_path: Path, llm: FakeLLM) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, database_path=tmp_path / "chat.db", history_turns=2)
    with TestClient(create_app(settings, llm)) as test_client:
        yield test_client


@pytest.fixture
def chat(client: TestClient) -> Chat:
    def send(message: str, *, user: str = "user-1", session: str = "session-1") -> dict:
        response = client.post(
            "/chat", json={"user_id": user, "session_id": session, "message": message}
        )
        assert response.status_code == 200, response.text
        return response.json()

    return send
