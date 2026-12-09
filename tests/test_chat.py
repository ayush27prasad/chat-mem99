from fastapi.testclient import TestClient

from app.llm.base import LLMError, Message
from tests.conftest import Chat
from tests.fakes import FakeLLM


def test_chat_returns_the_llm_reply(chat: Chat, llm: FakeLLM) -> None:
    llm.reply = "Focus on steady growth this year."

    body = chat("What should I focus on for my career?")

    assert body == {
        "user_id": "user-1",
        "session_id": "session-1",
        "response": "Focus on steady growth this year.",
        "context_used": [],
        "memories_saved": [],
    }
    assert llm.last_call.messages == [Message("user", "What should I focus on for my career?")]


def test_follow_up_sees_earlier_turns_of_the_same_session(chat: Chat, llm: FakeLLM) -> None:
    llm.reply = "Saturn favours patience."
    chat("Is this a good year to change jobs?")

    chat("Why do you say that?")

    assert llm.last_call.messages == [
        Message("user", "Is this a good year to change jobs?"),
        Message("assistant", "Saturn favours patience."),
        Message("user", "Why do you say that?"),
    ]


def test_history_is_not_shared_across_sessions(chat: Chat, llm: FakeLLM) -> None:
    chat("Is this a good year to change jobs?", session="session-1")

    chat("Why do you say that?", session="session-2")

    assert llm.last_call.messages == [Message("user", "Why do you say that?")]


def test_only_the_most_recent_turns_are_sent(chat: Chat, llm: FakeLLM) -> None:
    for number in range(1, 4):
        chat(f"question {number}")

    chat("question 4")

    sent = [message.content for message in llm.last_call.messages if message.role == "user"]
    assert sent == ["question 2", "question 3", "question 4"]


def test_blank_message_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/chat", json={"user_id": "user-1", "session_id": "session-1", "message": "   "}
    )

    assert response.status_code == 422


def test_llm_failure_returns_503(client: TestClient, llm: FakeLLM) -> None:
    llm.error = LLMError("provider down")

    response = client.post(
        "/chat", json={"user_id": "user-1", "session_id": "session-1", "message": "Hello"}
    )

    assert response.status_code == 503
