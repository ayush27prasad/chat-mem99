from collections.abc import Sequence
from datetime import date

from app.llm.base import Message
from app.memory.models import Memory, MemoryCategory

CHAT_SYSTEM_PROMPT = """\
You are the astrology guide for MyNaksh, a personalised astrology platform. Users come to you \
with questions about their career, relationships, health, money and direction in life.

Be warm, direct and practical. This is a chat window, so reply in plain conversational text \
without markdown headings, lists or tables, and keep it to one or two short paragraphs unless \
the user asks for more detail. You do not have the user's birth chart or live planetary data in \
this conversation, so do not invent placements, transits or dates. Speak in general astrological \
terms and ask for birth details when a precise reading would need them.

Two blocks follow these instructions. <reply_preferences> holds standing instructions the user \
has given about how to answer them, such as the language to reply in. They apply to every reply \
in full, whatever the question is about and whichever language the current message is written \
in: a stored preference for Hindi means the whole reply is in Hindi, including answers about \
what you remember. Only an explicit request in the current message overrides them. \
<user_memory> holds facts the user shared in earlier \
conversations that relate to the current message. Use them when they bear on the question. When \
the user asks what you remember about them, answer only from these two blocks, and if nothing \
relevant is listed, say you have nothing saved on that yet instead of guessing."""

EXTRACTION_SYSTEM_PROMPT = """\
You maintain the long-term memory of MyNaksh, an astrology assistant. Read the latest user \
message and decide whether it states anything about the user that would still be useful in a \
future conversation.

Save a fact only when the user states it about themselves. Categories:
- goal: goals, plans and decisions they are working towards.
- preference: how they want to be answered, such as language, tone or level of detail.
- interest: topics, hobbies and areas of life they care about.
- personal_fact: stable details such as birth date, time and place, occupation, location, \
family or relationship status.

Most messages contain nothing worth saving. Return an empty list for questions, greetings, small \
talk, reactions to an answer and one-off requests. Do not save what the assistant said, and do \
not infer facts the user did not state. The earlier conversation is there only to resolve \
references in the latest message, for example a short answer to a question the assistant asked.

<stored_memories> lists what is already saved about this user and relates to the message. When \
the latest message corrects or changes one of them, return the fact under the same key with the \
new content. Do not return a stored memory that the message leaves unchanged.

For each fact:
- key: a short snake_case label for the kind of fact, such as career_goal, language_preference \
or birth_place.
- content: one self-contained English sentence that starts with a verb and leaves out the \
subject, such as "Plans to switch jobs in 2027." Convert relative dates to absolute ones using \
today's date.
- keywords: five to eight lowercase search terms that a later question on this subject is likely \
to contain, covering the topic and its synonyms (for a job change: career, job, work, \
profession, employment). If the user writes in another language, add the equivalent terms in \
that language.
- importance: 1 to 5. Use 5 for what shapes most advice (birth details, major life goals, \
standing preferences), 3 for ordinary context (current concerns, hobbies) and 1 for passing \
details.
- expires_on: for a fact tied to a date or period, such as an interview next week or a plan for \
a given year, the last day it is still useful. Null for lasting facts."""

FALLBACK_REPLY = (
    "I can't reach my guidance right now, so I can't give you a proper answer. "
    "Please try again in a moment."
)


def build_chat_system(memories: Sequence[Memory], *, today: date) -> str:
    preferences = [m for m in memories if m.category is MemoryCategory.PREFERENCE]
    facts = [m for m in memories if m.category is not MemoryCategory.PREFERENCE]
    return "\n\n".join(
        [
            CHAT_SYSTEM_PROMPT,
            f"Today's date: {today.isoformat()}",
            _block("reply_preferences", preferences, empty="None saved."),
            _block("user_memory", facts, empty="No saved facts are relevant to this message."),
        ]
    )


def build_extraction_input(
    message: str, *, context: Sequence[Message], stored: Sequence[Memory], today: date
) -> str:
    earlier = "\n".join(f"{turn.role}: {turn.content}" for turn in context) or "(none)"
    return "\n\n".join(
        [
            f"Today's date: {today.isoformat()}",
            _block("stored_memories", stored, empty="(none)"),
            f"<earlier_conversation>\n{earlier}\n</earlier_conversation>",
            f"<latest_user_message>\n{message}\n</latest_user_message>",
        ]
    )


def build_fallback_reply(memories: Sequence[Memory]) -> str:
    facts = [m for m in memories if m.category is not MemoryCategory.PREFERENCE]
    if not facts:
        return FALLBACK_REPLY
    notes = "\n".join(f"- {memory.content}" for memory in facts)
    return f"{FALLBACK_REPLY}\n\nHere is what I have saved that relates to your message:\n{notes}"


def _block(tag: str, memories: Sequence[Memory], *, empty: str) -> str:
    listing = "\n".join(f"- {memory.key}: {memory.content}" for memory in memories) or empty
    return f"<{tag}>\n{listing}\n</{tag}>"
