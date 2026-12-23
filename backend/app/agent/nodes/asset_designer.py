"""Node 2: AssetDesigner — establishes cross-step palette and 640x460 coordinate anchors."""

from typing import Any

from app.agent.state import RecipeGraphState


async def design_visual_assets_node(state: RecipeGraphState) -> dict[str, Any]:
    """Synthesize shared `VisualSpec` from `state['outline']` for parallel step workers."""
    _ = state.get("outline")
    raise NotImplementedError("AssetDesigner LLM invocation is scheduled for Milestone 3")
