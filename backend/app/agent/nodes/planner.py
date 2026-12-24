"""Node 1: RecipePlanner — transforms one-sentence prompt into structured RecipeOutline."""

import logging
import time
from datetime import UTC, datetime
from typing import Any

from app.agent.prompts.templates import RECIPE_PLANNER_SYSTEM_PROMPT
from app.agent.runtime import get_runtime
from app.agent.state import RecipeGraphState
from app.schemas.recipe import RecipeManifest, RecipeOutline

logger = logging.getLogger(__name__)


async def plan_recipe_node(state: RecipeGraphState) -> dict[str, Any]:
    """Generate structured `RecipeOutline`, persist initial manifest, and stream SSE events."""
    recipe_id = state["recipe_id"]
    runtime = get_runtime(recipe_id)

    existing_outline = state.get("outline")
    if existing_outline is not None:
        await runtime.emit(
            "recipe_outline_ready",
            {"outline": existing_outline.model_dump(by_alias=True), "resumed": True},
        )
        return {"outline": existing_outline, "status": "generating"}

    started = time.perf_counter()
    logger.info("[%s] recipe_planner started (prompt=%r)", recipe_id, state["source_prompt"])
    await runtime.emit(
        "node_status",
        {"node": "recipe_planner", "status": "started"},
    )

    user_prompt = f"用户一句话菜谱需求：{state['source_prompt']}"
    async with runtime.limiter.slot(1):
        outline = await runtime.invoke_structured(
            RecipeOutline,
            RECIPE_PLANNER_SYSTEM_PROMPT,
            user_prompt,
        )

    initial_manifest = RecipeManifest(
        recipeId=recipe_id,
        ownerId=state.get("owner_id"),
        sourcePrompt=state["source_prompt"],
        status="generating",
        isPreset=False,
        createdAt=datetime.now(UTC),
        outline=outline,
        visualSpec=None,
        stepAssets={},
        metrics=runtime.snapshot_metrics(),
    )
    await runtime.repository.save_manifest(initial_manifest)

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "[%s] recipe_planner completed in %dms (title=%r, steps=%d)",
        recipe_id,
        duration_ms,
        outline.title,
        len(outline.steps),
    )
    await runtime.emit(
        "recipe_outline_ready",
        {"outline": outline.model_dump(by_alias=True)},
    )
    await runtime.emit(
        "node_status",
        {
            "node": "recipe_planner",
            "status": "completed",
            "durationMs": duration_ms,
            "stepCount": len(outline.steps),
        },
    )

    return {"outline": outline, "status": "generating"}
