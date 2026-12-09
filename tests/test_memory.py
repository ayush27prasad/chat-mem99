from app.memory.models import MemoryCandidate, MemoryCategory
from app.memory.retriever import search_terms
from tests.conftest import CAREER_GOAL, CRICKET_INTEREST, LANGUAGE_PREFERENCE, Chat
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

    assert sorted(body["context_used"]) == ["career_goal", "cricket_interest"]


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


def test_restated_fact_replaces_the_stored_one(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    llm.queue_extraction(
        MemoryCandidate(
            key="career_goal",
            category=MemoryCategory.GOAL,
            content="Plans to start a business in 2028.",
            keywords=["career", "business", "startup", "work"],
        )
    )
    chat("Actually I want to start my own business in 2028 instead.")

    body = chat("What do you remember about my career plans?", session="session-2")

    assert body["context_used"] == ["career_goal"]
    assert "Plans to start a business in 2028." in llm.last_call.system
    assert "switch jobs" not in llm.last_call.system


def test_retrieval_matches_word_variants(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")

    body = chat("Is switching professions a good idea?")

    assert body["context_used"] == ["career_goal"]


def test_search_terms_drop_filler_words() -> None:
    assert search_terms("What should I focus on for my career?") == ["focus", "career"]
    assert search_terms("Why do you say that?") == []
