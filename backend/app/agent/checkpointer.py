"""LangGraph SQLite checkpointer lifecycle manager and checkpoint history inspector."""

from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.config import settings
from app.schemas.events import CheckpointSummary


class CheckpointerManager:
    """Manages an async SQLite connection backing LangGraph's `AsyncSqliteSaver`."""

    def __init__(self, db_path: Path | None = None) -> None:
        self._db_path = db_path or settings.checkpoint_db_path
        self._conn: aiosqlite.Connection | None = None
        self._saver: AsyncSqliteSaver | None = None

    @property
    def saver(self) -> BaseCheckpointSaver[Any]:
        """Return the active checkpointer instance (must call `start()` first)."""
        if self._saver is None:
            raise RuntimeError("CheckpointerManager has not been started yet")
        return self._saver

    async def start(self) -> AsyncSqliteSaver:
        """Open SQLite connection in WAL mode and initialize LangGraph checkpoint tables."""
        if self._saver is not None:
            return self._saver
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self._db_path))
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.commit()
        self._saver = AsyncSqliteSaver(self._conn)
        await self._saver.setup()
        return self._saver

    async def close(self) -> None:
        """Close underlying SQLite connection cleanly on shutdown."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
            self._saver = None


def create_memory_checkpointer() -> MemorySaver:
    """Return an in-memory LangGraph checkpointer for lightweight isolated unit tests."""
    return MemorySaver()


def _extract_step_index(item: Any) -> int | None:
    if hasattr(item, "step_index"):
        return int(item.step_index)
    if isinstance(item, dict):
        raw = item.get("stepIndex") or item.get("step_index")
        if raw is not None:
            return int(raw)
    return None


async def inspect_recipe_checkpoints(
    compiled_graph: Any,
    recipe_id: str,
    *,
    limit: int = 50,
) -> list[CheckpointSummary]:
    """Read persisted superstep checkpoints for `thread_id = recipe_id`."""
    config = {"configurable": {"thread_id": recipe_id}}
    summaries: list[CheckpointSummary] = []

    async for snapshot in compiled_graph.aget_state_history(config, limit=limit):
        cfg = snapshot.config.get("configurable", {}) if snapshot.config else {}
        checkpoint_id = str(cfg.get("checkpoint_id", ""))
        metadata = snapshot.metadata or {}
        step_num = int(metadata.get("step", -1)) if isinstance(metadata, dict) else -1
        values = snapshot.values if isinstance(snapshot.values, dict) else {}

        completed_raw = values.get("completed_steps") or []
        completed_indices = sorted(
            {idx for item in completed_raw if (idx := _extract_step_index(item)) is not None}
        )

        summaries.append(
            CheckpointSummary(
                checkpointId=checkpoint_id,
                step=step_num,
                nextNodes=list(snapshot.next or ()),
                createdAt=str(snapshot.created_at) if snapshot.created_at else None,
                status=str(values.get("status", "")),
                hasOutline=values.get("outline") is not None,
                hasVisualSpec=values.get("visual_spec") is not None,
                completedStepIndices=completed_indices,
            )
        )

    return summaries
