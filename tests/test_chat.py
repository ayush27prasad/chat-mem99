from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.base import LLMError, Message
from app.main import create_app
from tests.conftest import CAREER_GOAL, LANGUAGE_PREFERENCE, Chat, send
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


def test_a_short_conversation_is_sent_in_full_without_a_summary(chat: Chat, llm: FakeLLM) -> None:
    ask(chat, 1, 3)

    chat("question 4")

    assert questions_sent(llm) == [1, 2, 3, 4]
    assert llm.summary_prompts == []
    assert "</conversation_summary>" not in llm.last_call.system


def test_older_turns_are_replaced_by_a_summary(chat: Chat, llm: FakeLLM) -> None:
    llm.summary = "The user asked questions 1 and 2."
    ask(chat, 1, 5)
    sent_while_summarising = questions_sent(llm)

    chat("question 6")

    assert sent_while_summarising == [1, 2, 3, 4, 5]
    assert questions_sent(llm) == [3, 4, 5, 6]
    assert llm.last_call.messages[0] == Message("user", "question 3")
    assert len(llm.last_call.messages) == 7
    assert (
        "<conversation_summary>\nThe user asked questions 1 and 2.\n</conversation_summary>"
        in llm.last_call.system
    )
    assert len(llm.summary_prompts) == 1
    assert "<current_summary>\n(none)\n</current_summary>" in llm.summary_prompts[0]
    assert "user: question 1\nassistant: fake reply\nuser: question 2" in llm.summary_prompts[0]
    assert "question 3" not in llm.summary_prompts[0]


def test_summary_is_extended_as_the_conversation_goes_on(chat: Chat, llm: FakeLLM) -> None:
    llm.summary = "First summary."
    ask(chat, 1, 6)
    llm.summary = "Second summary."

    chat("question 7")
    chat("question 8")

    assert len(llm.summary_prompts) == 2
    assert "<current_summary>\nFirst summary.\n</current_summary>" in llm.summary_prompts[1]
    assert "user: question 3\nassistant: fake reply\nuser: question 4" in llm.summary_prompts[1]
    assert "question 2" not in llm.summary_prompts[1]
    assert questions_sent(llm) == [5, 6, 7, 8]
    assert "Second summary." in llm.last_call.system
    assert "First summary." not in llm.last_call.system


def test_summary_is_not_shared_across_sessions(chat: Chat, llm: FakeLLM) -> None:
    for number in range(1, 7):
        chat(f"question {number}", session="session-1")

    chat("Hello", session="session-2")

    assert "</conversation_summary>" not in llm.last_call.system


def test_summary_failure_does_not_fail_the_chat_and_is_retried(chat: Chat, llm: FakeLLM) -> None:
    llm.summary_error = LLMError("provider down")
    ask(chat, 1, 6)

    body = chat("question 7")

    assert body["fallback"] is False
    assert questions_sent(llm) == [3, 4, 5, 6, 7]
    assert "</conversation_summary>" not in llm.last_call.system

    llm.summary_error = None
    chat("question 8")
    chat("question 9")

    assert "user: question 1" in llm.summary_prompts[0]
    assert "user: question 5" in llm.summary_prompts[0]
    assert questions_sent(llm) == [6, 7, 8, 9]
    assert "</conversation_summary>" in llm.last_call.system


def test_blank_message_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/chat", json={"user_id": "user-1", "session_id": "session-1", "message": "   "}
    )

    assert response.status_code == 422


def test_message_over_the_length_limit_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/chat", json={"user_id": "user-1", "session_id": "session-1", "message": "a" * 4001}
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


def test_missing_api_key_returns_the_fallback_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    settings = Settings(_env_file=None, database_path=tmp_path / "chat.db")

    with TestClient(create_app(settings)) as client:
        body = send(client, "What should I focus on for my career?")

    assert body["fallback"] is True
    assert body["memories_saved"] == []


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


def ask(chat: Chat, first: int, last: int) -> None:
    for number in range(first, last + 1):
        chat(f"question {number}")


def questions_sent(llm: FakeLLM) -> list[int]:
    return [
        int(message.content.removeprefix("question "))
        for message in llm.last_call.messages
        if message.role == "user"
    ]
