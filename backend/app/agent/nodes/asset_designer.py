"""Node 2: AssetDesigner — establishes cross-step palette and 640x460 coordinate anchors."""

import logging
import time
from typing import Any

from app.agent.prompts.templates import (
    ASSET_DESIGNER_SYSTEM_PROMPT,
    build_asset_designer_user_prompt,
)
from app.agent.runtime import get_runtime
from app.agent.state import RecipeGraphState
from app.schemas.recipe import VisualSpec

logger = logging.getLogger(__name__)

_BASE_STUDIO_PALETTE: dict[str, str] = {
    "stage_ink": "#1B1412",
    "wok_iron": "#2A1D17",
    "vermilion": "#C63A1C",
    "chili_gold": "#E2A326",
    "jade_green": "#3F7A31",
    "porcelain_cream": "#FFF8EA",
}


async def design_visual_assets_node(state: RecipeGraphState) -> dict[str, Any]:
    """Synthesize shared `VisualSpec` from `state['outline']` for parallel step subgraphs."""
    recipe_id = state["recipe_id"]
    runtime = get_runtime(recipe_id)
    outline = state.get("outline")
    if outline is None:
        return {"errors": ["Cannot design visual spec without RecipeOutline"]}

    existing_spec = state.get("visual_spec")
    if existing_spec is not None:
        await runtime.emit(
            "visual_spec_ready",
            {"visualSpec": existing_spec.model_dump(by_alias=True), "resumed": True},
        )
        return {"visual_spec": existing_spec}

    started = time.perf_counter()
    logger.info("[%s] asset_designer started", recipe_id)
    await runtime.emit(
        "node_status",
        {"node": "asset_designer", "status": "started"},
    )

    user_prompt = build_asset_designer_user_prompt(outline)
    async with runtime.limiter.slot(1):
        visual_spec = await runtime.invoke_structured(
            VisualSpec,
            ASSET_DESIGNER_SYSTEM_PROMPT,
            user_prompt,
        )

    visual_spec.canvas_viewbox = "0 0 640 460"
    merged_palette = dict(_BASE_STUDIO_PALETTE)
    merged_palette.update(visual_spec.color_palette)
    visual_spec.color_palette = merged_palette

    if not visual_spec.shared_layer_conventions:
        visual_spec.shared_layer_conventions = [
            "layer_flame",
            "layer_vessel",
            "layer_wok_ingredients",
            "layer_hotspot_bowl",
            "layer_spatula",
        ]

    await runtime.repository.update_visual_spec(
        recipe_id,
        visual_spec,
        metrics=runtime.snapshot_metrics(),
    )

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "[%s] asset_designer completed in %dms (vessel=%s, colors=%d)",
        recipe_id,
        duration_ms,
        visual_spec.primary_vessel,
        len(visual_spec.color_palette),
    )
    await runtime.emit(
        "visual_spec_ready",
        {"visualSpec": visual_spec.model_dump(by_alias=True)},
    )
    await runtime.emit(
        "node_status",
        {"node": "asset_designer", "status": "completed", "durationMs": duration_ms},
    )

    return {"visual_spec": visual_spec}
