from datetime import date, timedelta

import pytest

from app.memory.models import MemoryCandidate, MemoryCategory
from app.memory.retriever import search_terms
from tests.conftest import (
    CAREER_GOAL,
    CRICKET_INTEREST,
    INTERVIEW,
    LANGUAGE_PREFERENCE,
    Chat,
    ClientFactory,
    send,
)
from tests.fakes import FakeLLM


def test_memory_is_saved_and_recalled_in_a_later_session(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    first = chat("I'm planning to switch jobs next year.", session="session-1")

    second = chat("What do you remember about my career plans?", session="session-2")

    assert first["memories_saved"] == ["career_goal"]
    assert second["context_used"] == ["career_goal"]
    assert "Plans to switch jobs in 2027." in llm.last_call.system


def test_irrelevant_memories_are_kept_out_of_the_prompt(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL, CRICKET_INTEREST)
    chat("I'm planning to switch jobs next year, and I love playing cricket.")

    body = chat("What should I focus on for my career?")

    assert body["context_used"] == ["career_goal"]
    assert "cricket" not in llm.last_call.system.lower()


def test_preferences_apply_to_every_question(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL, LANGUAGE_PREFERENCE)
    chat("I'm planning to switch jobs next year, and I prefer advice in Hindi.")

    career = chat("What should I focus on for my career?")
    unrelated = chat("What does a retrograde mean?")

    assert career["context_used"] == ["language_preference", "career_goal"]
    assert unrelated["context_used"] == ["language_preference"]


def test_bare_follow_up_keeps_the_memories_of_the_previous_question(
    chat: Chat, llm: FakeLLM
) -> None:
    llm.queue_extraction(CAREER_GOAL, CRICKET_INTEREST)
    chat("I'm planning to switch jobs next year, and I love playing cricket.")
    chat("What should I focus on for my career?")

    body = chat("Why do you say that?")

    assert body["context_used"] == ["career_goal"]


def test_question_about_everything_returns_saved_memories(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL, CRICKET_INTEREST)
    chat("I'm planning to switch jobs next year, and I love playing cricket.")

    body = chat("What do you know about me?", session="session-2")

    assert body["context_used"] == ["career_goal", "cricket_interest"]


def test_message_without_durable_facts_saves_nothing(chat: Chat, llm: FakeLLM) -> None:
    first = chat("What does a retrograde mean?")

    second = chat("What do you know about me?")

    assert first["memories_saved"] == []
    assert second["context_used"] == []
    assert "No saved facts" in llm.last_call.system


def test_memories_are_not_shared_between_users(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.", user="user-1")

    body = chat("What do you remember about my career plans?", user="user-2")

    assert body["context_used"] == []


def test_retrieval_matches_word_variants(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")

    body = chat("Is switching professions a good idea?")

    assert body["context_used"] == ["career_goal"]


def test_search_terms_drop_filler_words() -> None:
    assert search_terms("What should I focus on for my career?") == ["focus", "career"]
    assert search_terms("Why do you say that?") == []
    assert search_terms("मेरे करियर के लिए क्या सही रहेगा?") == ["करियर", "सही", "रहेगा"]
    assert search_terms("Aisa kyun kaha?") == []


def test_question_in_hindi_finds_a_memory_by_its_hindi_keywords(chat: Chat, llm: FakeLLM) -> None:
    keywords = [*CAREER_GOAL.keywords, "करियर", "नौकरी", "naukri"]
    llm.queue_extraction(CAREER_GOAL.model_copy(update={"keywords": keywords}))
    chat("I'm planning to switch jobs next year.")

    about_career = chat("मेरे करियर के लिए क्या सही रहेगा?", session="session-2")
    about_today = chat("मुझे आज क्या करना चाहिए?", session="session-3")

    assert about_career["context_used"] == ["career_goal"]
    assert about_today["context_used"] == []


def test_hindi_follow_up_keeps_the_memories_of_the_previous_question(
    chat: Chat, llm: FakeLLM
) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    chat("What should I focus on for my career?")

    body = chat("ऐसा क्यों कहा?")

    assert body["context_used"] == ["career_goal"]


def test_correction_updates_the_stored_memory(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    llm.queue_extraction(
        CAREER_GOAL.model_copy(update={"content": "Plans to start a business in 2028."})
    )

    corrected = chat("Actually, forget the job switch. I plan to start a business in 2028.")
    recalled = chat("What do you remember about my career plans?", session="session-2")

    assert "career_goal: Plans to switch jobs in 2027." in llm.extraction_prompts[1]
    assert corrected["memories_saved"] == []
    assert corrected["memories_updated"] == ["career_goal"]
    assert recalled["context_used"] == ["career_goal"]
    assert "Plans to start a business in 2028." in llm.last_call.system
    assert "switch jobs" not in llm.last_call.system


def test_unchanged_fact_is_not_saved_again(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    llm.queue_extraction(CAREER_GOAL)

    body = chat("As I said, I'm switching jobs next year.")

    assert body["memories_saved"] == []
    assert body["memories_updated"] == []


@pytest.mark.parametrize(
    ("goal_importance", "plan_importance", "expected"),
    [(5, 1, "career_goal"), (1, 5, "career_plan")],
)
def test_more_important_memory_wins_when_matches_exceed_the_limit(
    make_client: ClientFactory,
    llm: FakeLLM,
    goal_importance: int,
    plan_importance: int,
    expected: str,
) -> None:
    client = make_client(memory_top_k=1)
    llm.queue_extraction(
        _career_memory("career_goal", goal_importance),
        _career_memory("career_plan", plan_importance),
    )
    send(client, "I want to grow at work.")

    body = send(client, "Any career advice?")

    assert body["context_used"] == [expected]


def test_expired_memory_is_dropped(chat: Chat, llm: FakeLLM) -> None:
    yesterday = date.today() - timedelta(days=1)
    llm.queue_extraction(INTERVIEW.model_copy(update={"expires_on": yesterday}))
    chat("I had a job interview yesterday.")

    body = chat("Any advice for my interview?", session="session-2")

    assert body["context_used"] == []


def test_memory_is_kept_through_its_expiry_date(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(INTERVIEW.model_copy(update={"expires_on": date.today()}))
    chat("I have a job interview today.")

    body = chat("Any advice for my interview?", session="session-2")

    assert body["context_used"] == ["upcoming_interview"]


def _career_memory(key: str, importance: int) -> MemoryCandidate:
    return MemoryCandidate(
        key=key,
        category=MemoryCategory.GOAL,
        content="Wants to grow at work.",
        keywords=["career", "work"],
        importance=importance,
        expires_on=None,
    )
