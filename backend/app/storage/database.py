"""Lightweight SQLite schema initialization for persisted recipe metadata."""

from pathlib import Path

import aiosqlite

CREATE_RECIPES_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS recipes (
    recipe_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    subtitle TEXT NOT NULL DEFAULT '',
    source_prompt TEXT NOT NULL,
    step_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    is_preset INTEGER NOT NULL DEFAULT 0,
    manifest_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


async def init_database(db_path: Path) -> None:
    """Create parent directory and initialize SQLite tables if not present."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(CREATE_RECIPES_TABLE_SQL)
        await db.commit()
