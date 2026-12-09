from datetime import UTC, date, datetime

import aiosqlite
from pydantic import BaseModel


class SavedMemory(BaseModel):
    key: str
    category: str
    content: str
    importance: int
    expires_on: date | None
    updated_at: datetime


class UserDataStore:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def memories(self, user_id: str, *, today: date) -> list[SavedMemory]:
        cursor = await self._db.execute(
            """
            SELECT key, category, content, importance, expires_on, updated_at
            FROM memories
            WHERE user_id = ? AND (expires_on IS NULL OR expires_on >= ?)
            ORDER BY importance DESC, updated_at DESC, id DESC
            """,
            (user_id, today.isoformat()),
        )
        return [
            SavedMemory(
                key=row["key"],
                category=row["category"],
                content=row["content"],
                importance=row["importance"],
                expires_on=row["expires_on"],
                updated_at=datetime.fromisoformat(row["updated_at"]).replace(tzinfo=UTC),
            )
            for row in await cursor.fetchall()
        ]

    async def delete(self, user_id: str) -> None:
        await self._db.execute("DELETE FROM memories WHERE user_id = ?", (user_id,))
        await self._db.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        await self._db.execute("DELETE FROM session_summaries WHERE user_id = ?", (user_id,))
        await self._db.commit()
