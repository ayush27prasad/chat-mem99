from fastapi.testclient import TestClient

from app.llm.base import LLMError, Message
from tests.conftest import CAREER_GOAL, LANGUAGE_PREFERENCE, Chat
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
        "memories_updated": [],
        "fallback": False,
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


def test_llm_outage_returns_a_fallback_reply_with_the_relevant_memories(
    chat: Chat, llm: FakeLLM
) -> None:
    llm.queue_extraction(CAREER_GOAL, LANGUAGE_PREFERENCE)
    chat("I'm planning to switch jobs next year, and I prefer advice in Hindi.")
    llm.generate_error = LLMError("provider down")

    body = chat("What do you remember about my career plans?", session="session-2")

    assert body["fallback"] is True
    assert body["context_used"] == ["language_preference", "career_goal"]
    assert "Plans to switch jobs in 2027." in body["response"]
    assert "Hindi" not in body["response"]


def test_fallback_turn_is_not_added_to_history(chat: Chat, llm: FakeLLM) -> None:
    llm.generate_error = LLMError("provider down")
    chat("First question")
    llm.generate_error = None

    chat("Second question")

    assert llm.last_call.messages == [Message("user", "Second question")]


def test_memories_are_still_saved_when_the_reply_fails(chat: Chat, llm: FakeLLM) -> None:
    llm.generate_error = LLMError("provider down")
    llm.queue_extraction(CAREER_GOAL)

    body = chat("I'm planning to switch jobs next year.")

    assert body["fallback"] is True
    assert body["memories_saved"] == ["career_goal"]


def test_extraction_failure_does_not_fail_the_chat(chat: Chat, llm: FakeLLM) -> None:
    llm.extraction_error = LLMError("provider down")

    body = chat("I'm planning to switch jobs next year.")

    assert body["response"] == "fake reply"
    assert body["fallback"] is False
    assert body["memories_saved"] == []
