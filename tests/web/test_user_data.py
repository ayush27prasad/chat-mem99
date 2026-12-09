from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.llm.base import Message
from tests.conftest import CAREER_GOAL, CRICKET_INTEREST, INTERVIEW, send
from tests.fakes import FakeLLM


def test_index_serves_the_chat_page(web_client: TestClient) -> None:
    response = web_client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<title>Memory Chat</title>" in response.text


def test_health(web_client: TestClient) -> None:
    assert web_client.get("/health").json() == {"status": "ok"}


def test_lists_what_is_saved_for_a_user(web_client: TestClient, llm: FakeLLM) -> None:
    llm.queue_extraction(CRICKET_INTEREST, CAREER_GOAL)
    send(web_client, "I love cricket and I'm planning to switch jobs next year.")

    body = web_client.get("/users/user-1/memories").json()

    assert body["user_id"] == "user-1"
    assert [memory["key"] for memory in body["memories"]] == ["career_goal", "cricket_interest"]
    assert body["memories"][0] | {"updated_at": None} == {
        "key": "career_goal",
        "category": "goal",
        "content": "Plans to switch jobs in 2027.",
        "importance": 5,
        "expires_on": None,
        "updated_at": None,
    }


def test_memory_list_is_per_user(web_client: TestClient, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    send(web_client, "I'm planning to switch jobs next year.", user="user-1")

    assert web_client.get("/users/user-2/memories").json()["memories"] == []


def test_expired_memories_are_not_listed(web_client: TestClient, llm: FakeLLM) -> None:
    yesterday = date.today() - timedelta(days=1)
    llm.queue_extraction(INTERVIEW.model_copy(update={"expires_on": yesterday}))
    send(web_client, "I had a job interview yesterday.")

    assert web_client.get("/users/user-1/memories").json()["memories"] == []


def test_session_summary_appears_once_older_turns_are_folded_in(
    web_client: TestClient, llm: FakeLLM
) -> None:
    llm.summary = "The user asked questions 1 and 2."
    url = "/users/user-1/sessions/session-1/summary"
    for number in range(1, 5):
        send(web_client, f"question {number}")
    before = web_client.get(url).json()

    send(web_client, "question 5")
    after = web_client.get(url).json()

    assert before == {"summary": None, "updated_at": None}
    assert after["summary"] == "The user asked questions 1 and 2."
    assert after["updated_at"] is not None
    assert web_client.get("/users/user-1/sessions/session-2/summary").json()["summary"] is None


def test_delete_removes_memories_and_history(web_client: TestClient, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    send(web_client, "I'm planning to switch jobs next year.")

    response = web_client.delete("/users/user-1")
    after = send(web_client, "What do you remember about my career plans?")

    assert response.status_code == 204
    assert web_client.get("/users/user-1/memories").json()["memories"] == []
    assert after["context_used"] == []
    assert llm.last_call.messages == [
        Message("user", "What do you remember about my career plans?")
    ]


def test_delete_removes_the_conversation_summary(web_client: TestClient, llm: FakeLLM) -> None:
    for number in range(1, 6):
        send(web_client, f"question {number}")

    web_client.delete("/users/user-1")
    send(web_client, "question 6")

    assert llm.summary_prompts != []
    assert "</conversation_summary>" not in llm.last_call.system


def test_delete_leaves_other_users_alone(web_client: TestClient, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    send(web_client, "I'm planning to switch jobs next year.", user="user-1")

    web_client.delete("/users/user-2")

    assert len(web_client.get("/users/user-1/memories").json()["memories"]) == 1
