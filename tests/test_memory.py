import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.database import FTS_TOKENIZER, SCHEMA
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


def test_hindi_words_that_share_consonants_do_not_match(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL.model_copy(update={"keywords": ["money", "पैसा"]}))
    chat("I want to save more money this year.")

    body = chat("मेरे पास समय नहीं है", session="session-2")

    assert body["context_used"] == []


def test_index_built_with_another_tokenizer_is_rebuilt(
    tmp_path: Path, make_client: ClientFactory
) -> None:
    with sqlite3.connect(tmp_path / "chat.db") as db:
        db.executescript(SCHEMA.replace(FTS_TOKENIZER, "porter unicode61 remove_diacritics 2"))
        db.execute(
            """
            INSERT INTO memories
                (user_id, key, category, content, keywords, importance, source_session_id)
            VALUES ('user-1', 'savings_goal', 'goal', 'Wants to save more.', 'money पैसा', 4, 's0')
            """
        )
    client = make_client()

    assert send(client, "मेरे पास समय नहीं है")["context_used"] == []
    assert send(client, "पैसा कैसे बचाऊँ?")["context_used"] == ["savings_goal"]


@pytest.mark.parametrize(
    "question",
    ["What do you remember?", "Do you remember me?", "आप मेरे बारे में क्या जानते हैं?"],
)
def test_open_recall_question_returns_the_saved_memories(
    chat: Chat, llm: FakeLLM, question: str
) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")

    body = chat(question, session="session-2")

    assert body["context_used"] == ["career_goal"]


def test_second_bare_follow_up_still_keeps_the_memories(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    chat("What should I focus on for my career?")
    chat("Why do you say that?")

    body = chat("And then?")

    assert body["context_used"] == ["career_goal"]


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


def test_much_stronger_keyword_match_beats_importance(
    make_client: ClientFactory, llm: FakeLLM
) -> None:
    client = make_client(memory_top_k=1)
    travel = CRICKET_INTEREST.model_copy(
        update={
            "key": "travel_plan",
            "content": "Wants to travel more.",
            "keywords": ["travel", "trip", "work"],
            "importance": 5,
        }
    )
    llm.queue_extraction(travel, CAREER_GOAL.model_copy(update={"importance": 1}))
    send(client, "I want to travel more, and I'm planning to switch jobs next year.")

    body = send(client, "How will my career, job and profession go at work?", session="session-2")

    assert body["context_used"] == ["career_goal"]


def test_correction_replaces_the_search_keywords(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(CAREER_GOAL)
    chat("I'm planning to switch jobs next year.")
    bakery = {"content": "Plans to open a bakery in 2028.", "keywords": ["bakery", "startup"]}
    llm.queue_extraction(CAREER_GOAL.model_copy(update=bakery))
    chat("Actually, forget the job switch. I plan to open a bakery in 2028.")

    by_new_keyword = chat("How should I prepare for the startup?", session="session-2")
    by_old_keyword = chat("Which profession suits me?", session="session-3")

    assert by_new_keyword["context_used"] == ["career_goal"]
    assert by_old_keyword["context_used"] == []


def test_new_expiry_on_an_unchanged_fact_is_saved(chat: Chat, llm: FakeLLM) -> None:
    today = date.today()
    llm.queue_extraction(INTERVIEW.model_copy(update={"expires_on": today}))
    chat("I have a job interview today.")
    llm.queue_extraction(INTERVIEW.model_copy(update={"expires_on": today + timedelta(days=7)}))

    body = chat("The interview got moved to next week.")

    assert body["memories_updated"] == ["upcoming_interview"]


def test_key_returned_twice_in_one_extraction_is_saved_once(chat: Chat, llm: FakeLLM) -> None:
    llm.queue_extraction(
        CAREER_GOAL,
        CAREER_GOAL.model_copy(update={"content": "Plans to switch jobs in early 2027."}),
    )

    body = chat("I'm planning to switch jobs early next year.")

    assert body["memories_saved"] == ["career_goal"]
    assert body["memories_updated"] == []


def test_extractor_is_given_the_previous_turn_and_todays_date(chat: Chat, llm: FakeLLM) -> None:
    llm.reply = "Which year are you planning it for?"
    chat("I want to change jobs.")

    chat("2027")

    today = f"Today's date: {date.today().isoformat()}"
    assert "assistant: Which year are you planning it for?" in llm.extraction_prompts[-1]
    assert today in llm.extraction_prompts[-1]
    assert today in llm.last_call.system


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
