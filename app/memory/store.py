from collections.abc import Iterable, Sequence

import aiosqlite

from app.memory.models import Memory, MemoryCandidate, MemoryCategory

_COLUMNS = "m.id, m.key, m.category, m.content"


class MemoryStore:
    """Long-term memory: one row per fact about a user, indexed with FTS5."""

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def save(
        self, user_id: str, session_id: str, candidates: Sequence[MemoryCandidate]
    ) -> None:
        if not candidates:
            return
        await self._db.executemany(
            """
            INSERT INTO memories (user_id, key, category, content, keywords, source_session_id)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, key) DO UPDATE SET
                category = excluded.category,
                content = excluded.content,
                keywords = excluded.keywords,
                source_session_id = excluded.source_session_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            [
                (
                    user_id,
                    candidate.key,
                    candidate.category,
                    candidate.content,
                    " ".join(candidate.keywords),
                    session_id,
                )
                for candidate in candidates
            ],
        )
        await self._db.commit()

    async def search(self, user_id: str, terms: Sequence[str], *, limit: int) -> list[Memory]:
        if not terms:
            return []
        cursor = await self._db.execute(
            f"""
            SELECT {_COLUMNS} FROM memories_fts
            JOIN memories m ON m.id = memories_fts.rowid
            WHERE memories_fts MATCH ? AND m.user_id = ?
            ORDER BY memories_fts.rank
            LIMIT ?
            """,
            (" OR ".join(f'"{term}"' for term in terms), user_id, limit),
        )
        return _to_memories(await cursor.fetchall())

    async def by_category(
        self, user_id: str, category: MemoryCategory, *, limit: int
    ) -> list[Memory]:
        cursor = await self._db.execute(
            f"""
            SELECT {_COLUMNS} FROM memories m
            WHERE m.user_id = ? AND m.category = ?
            ORDER BY m.updated_at DESC, m.id DESC
            LIMIT ?
            """,
            (user_id, category, limit),
        )
        return _to_memories(await cursor.fetchall())

    async def recent(self, user_id: str, *, limit: int) -> list[Memory]:
        cursor = await self._db.execute(
            f"""
            SELECT {_COLUMNS} FROM memories m
            WHERE m.user_id = ?
            ORDER BY m.updated_at DESC, m.id DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        return _to_memories(await cursor.fetchall())


def _to_memories(rows: Iterable[aiosqlite.Row]) -> list[Memory]:
    return [
        Memory(
            id=row["id"],
            key=row["key"],
            category=MemoryCategory(row["category"]),
            content=row["content"],
        )
        for row in rows
    ]
