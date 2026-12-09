from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

FTS_TOKENIZER = "porter unicode61 remove_diacritics 2 categories 'L* N* Co Mn Mc'"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages (user_id, session_id, id);

CREATE TABLE IF NOT EXISTS session_summaries (
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    summary TEXT NOT NULL,
    last_message_id INTEGER NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, session_id)
);

CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    key TEXT NOT NULL,
    category TEXT NOT NULL,
    content TEXT NOT NULL,
    keywords TEXT NOT NULL,
    importance INTEGER NOT NULL,
    expires_on TEXT,
    source_session_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, key)
);

CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
    key, category, content, keywords,
    content='memories', content_rowid='id',
    tokenize="{FTS_TOKENIZER}"
);

CREATE TRIGGER IF NOT EXISTS memories_after_insert AFTER INSERT ON memories BEGIN
    INSERT INTO memories_fts (rowid, key, category, content, keywords)
    VALUES (new.id, new.key, new.category, new.content, new.keywords);
END;

CREATE TRIGGER IF NOT EXISTS memories_after_delete AFTER DELETE ON memories BEGIN
    INSERT INTO memories_fts (memories_fts, rowid, key, category, content, keywords)
    VALUES ('delete', old.id, old.key, old.category, old.content, old.keywords);
END;

CREATE TRIGGER IF NOT EXISTS memories_after_update AFTER UPDATE ON memories BEGIN
    INSERT INTO memories_fts (memories_fts, rowid, key, category, content, keywords)
    VALUES ('delete', old.id, old.key, old.category, old.content, old.keywords);
    INSERT INTO memories_fts (rowid, key, category, content, keywords)
    VALUES (new.id, new.key, new.category, new.content, new.keywords);
END;
"""


@asynccontextmanager
async def connect(path: Path) -> AsyncIterator[aiosqlite.Connection]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        yield db


async def init_db(path: Path) -> None:
    async with connect(path) as db:
        await db.execute("PRAGMA journal_mode = WAL")
        rebuild = await _drop_index_built_with_another_tokenizer(db)
        await db.executescript(SCHEMA)
        if rebuild:
            await db.execute("INSERT INTO memories_fts (memories_fts) VALUES ('rebuild')")
        await db.commit()


async def _drop_index_built_with_another_tokenizer(db: aiosqlite.Connection) -> bool:
    cursor = await db.execute("SELECT sql FROM sqlite_master WHERE name = 'memories_fts'")
    row = await cursor.fetchone()
    if row is None or FTS_TOKENIZER in row["sql"]:
        return False
    await db.execute("DROP TABLE memories_fts")
    return True
