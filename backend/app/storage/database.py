"""Lightweight SQLite schema initialization and CRUD index operations for recipe metadata."""

from datetime import datetime
from pathlib import Path

import aiosqlite

from app.schemas.recipe import RecipeManifest, RecipeSummary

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

CREATE_RECIPES_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_recipes_listing
ON recipes (is_preset DESC, created_at DESC);
"""

UPSERT_RECIPE_SQL = """
INSERT INTO recipes (
    recipe_id,
    title,
    subtitle,
    source_prompt,
    step_count,
    status,
    is_preset,
    manifest_path,
    created_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(recipe_id) DO UPDATE SET
    title = excluded.title,
    subtitle = excluded.subtitle,
    source_prompt = excluded.source_prompt,
    step_count = excluded.step_count,
    status = excluded.status,
    is_preset = excluded.is_preset,
    manifest_path = excluded.manifest_path,
    created_at = excluded.created_at;
"""


async def init_database(db_path: Path) -> None:
    """Create parent directory and initialize SQLite tables with WAL concurrency mode."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute(CREATE_RECIPES_TABLE_SQL)
        await db.execute(CREATE_RECIPES_INDEX_SQL)
        await db.commit()


async def upsert_recipe_index(
    db_path: Path,
    manifest: RecipeManifest,
    manifest_path: Path,
) -> None:
    """Insert or update a recipe metadata row inside SQLite."""
    await init_database(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            UPSERT_RECIPE_SQL,
            (
                manifest.recipe_id,
                manifest.outline.title,
                manifest.outline.subtitle,
                manifest.source_prompt,
                len(manifest.outline.steps),
                manifest.status,
                1 if manifest.is_preset else 0,
                str(manifest_path),
                manifest.created_at.isoformat(),
            ),
        )
        await db.commit()


async def query_recipe_summaries(db_path: Path) -> list[RecipeSummary]:
    """Return indexed recipe summaries ordered with presets first, then newest first."""
    if not db_path.exists():
        return []
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT recipe_id, title, subtitle, step_count, status, is_preset, created_at
            FROM recipes
            ORDER BY is_preset DESC, created_at DESC
            """
        )
        rows = await cursor.fetchall()

    return [
        RecipeSummary(
            recipeId=row["recipe_id"],
            title=row["title"],
            subtitle=row["subtitle"],
            stepCount=int(row["step_count"]),
            status=row["status"],
            isPreset=bool(row["is_preset"]),
            createdAt=datetime.fromisoformat(row["created_at"]),
        )
        for row in rows
    ]
