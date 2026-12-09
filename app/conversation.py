from dataclasses import dataclass

import aiosqlite

from app.llm.base import Message


@dataclass(frozen=True, slots=True)
class LoggedMessage:
    id: int
    message: Message


@dataclass(frozen=True, slots=True)
class Conversation:
    """A session so far: a summary of its older turns and the turns that follow it."""

    summary: str | None
    unsummarised: list[LoggedMessage]

    def recent(self, *, turns: int) -> list[Message]:
        return [logged.message for logged in self.unsummarised[-turns * 2 :]]

    def older_than(self, *, turns: int) -> list[LoggedMessage]:
        return self.unsummarised[: -turns * 2]


class ConversationStore:
    """Short-term memory: the message log of each session and the summary of its older turns."""

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def load(self, user_id: str, session_id: str) -> Conversation:
        cursor = await self._db.execute(
            """
            SELECT summary, last_message_id FROM session_summaries
            WHERE user_id = ? AND session_id = ?
            """,
            (user_id, session_id),
        )
        saved = await cursor.fetchone()
        cursor = await self._db.execute(
            """
            SELECT id, role, content FROM messages
            WHERE user_id = ? AND session_id = ? AND id > ?
            ORDER BY id
            """,
            (user_id, session_id, saved["last_message_id"] if saved else 0),
        )
        return Conversation(
            summary=saved["summary"] if saved else None,
            unsummarised=[
                LoggedMessage(row["id"], Message(row["role"], row["content"]))
                for row in await cursor.fetchall()
            ],
        )

    async def append_turn(
        self, user_id: str, session_id: str, *, user_message: str, assistant_message: str
    ) -> None:
        await self._db.executemany(
            "INSERT INTO messages (user_id, session_id, role, content) VALUES (?, ?, ?, ?)",
            [
                (user_id, session_id, "user", user_message),
                (user_id, session_id, "assistant", assistant_message),
            ],
        )
        await self._db.commit()

    async def save_summary(
        self, user_id: str, session_id: str, *, summary: str, last_message_id: int
    ) -> None:
        await self._db.execute(
            """
            INSERT INTO session_summaries (user_id, session_id, summary, last_message_id)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (user_id, session_id) DO UPDATE SET
                summary = excluded.summary,
                last_message_id = excluded.last_message_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, session_id, summary, last_message_id),
        )
        await self._db.commit()
