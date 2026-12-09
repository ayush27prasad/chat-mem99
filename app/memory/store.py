from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

import aiosqlite

from app.memory.models import Memory, MemoryCandidate, MemoryCategory

_COLUMNS = "m.id, m.key, m.category, m.content"
_BY_IMPORTANCE = "m.importance DESC, m.updated_at DESC, m.id DESC"
_BY_RELEVANCE_AND_IMPORTANCE = "memories_fts.rank * (1.0 + m.importance / 5.0)"


@dataclass(frozen=True, slots=True)
class SaveOutcome:
    created: list[str]
    updated: list[str]


class MemoryStore:
    """Long-term memory: one row per fact about a user, indexed with FTS5."""

    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def save(
        self, user_id: str, session_id: str, candidates: Sequence[MemoryCandidate]
    ) -> SaveOutcome:
        outcome = SaveOutcome(created=[], updated=[])
        for candidate in {candidate.key: candidate for candidate in candidates}.values():
            stored = await self._stored_fact(user_id, candidate.key)
            if stored == (candidate.content, _iso(candidate.expires_on)):
                continue
            await self._upsert(user_id, session_id, candidate)
            (outcome.created if stored is None else outcome.updated).append(candidate.key)
        await self._db.commit()
        return outcome

    async def delete_expired(self, user_id: str, today: date) -> None:
        await self._db.execute(
            "DELETE FROM memories WHERE user_id = ? AND expires_on < ?",
            (user_id, today.isoformat()),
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
            ORDER BY {_BY_RELEVANCE_AND_IMPORTANCE}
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
            ORDER BY {_BY_IMPORTANCE}
            LIMIT ?
            """,
            (user_id, category, limit),
        )
        return _to_memories(await cursor.fetchall())

    async def most_important(self, user_id: str, *, limit: int) -> list[Memory]:
        cursor = await self._db.execute(
            f"""
            SELECT {_COLUMNS} FROM memories m
            WHERE m.user_id = ?
            ORDER BY {_BY_IMPORTANCE}
            LIMIT ?
            """,
            (user_id, limit),
        )
        return _to_memories(await cursor.fetchall())

    async def _stored_fact(self, user_id: str, key: str) -> tuple[str, str | None] | None:
        cursor = await self._db.execute(
            "SELECT content, expires_on FROM memories WHERE user_id = ? AND key = ?",
            (user_id, key),
        )
        row = await cursor.fetchone()
        return (row["content"], row["expires_on"]) if row else None

    async def _upsert(self, user_id: str, session_id: str, candidate: MemoryCandidate) -> None:
        await self._db.execute(
            """
            INSERT INTO memories
                (user_id, key, category, content, keywords, importance, expires_on,
                 source_session_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, key) DO UPDATE SET
                category = excluded.category,
                content = excluded.content,
                keywords = excluded.keywords,
                importance = excluded.importance,
                expires_on = excluded.expires_on,
                source_session_id = excluded.source_session_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                candidate.key,
                candidate.category,
                candidate.content,
                " ".join(candidate.keywords),
                candidate.importance,
                _iso(candidate.expires_on),
                session_id,
            ),
        )


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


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
