import aiosqlite

from app.llm.base import Message


class ConversationStore:
    """Short-term memory: the message log of each session."""

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def recent(self, user_id: str, session_id: str, *, turns: int) -> list[Message]:
        cursor = await self._db.execute(
            """
            SELECT role, content FROM messages
            WHERE user_id = ? AND session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, session_id, turns * 2),
        )
        rows = await cursor.fetchall()
        return [Message(row["role"], row["content"]) for row in reversed(rows)]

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
