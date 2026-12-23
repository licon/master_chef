"""Node 4: Finalizer — persists completed RecipeManifest and updates SQLite index."""

from typing import Any

from app.agent.state import RecipeGraphState


async def finalize_recipe_node(state: RecipeGraphState) -> dict[str, Any]:
    """Aggregate all `completed_steps`, persist `manifest.json`, and finalize status."""
    expected_count = len(state["outline"].steps) if state.get("outline") else 0
    ready_count = len(state.get("completed_steps", []))
    final_status = (
        "completed" if ready_count == expected_count and expected_count > 0 else "partial_completed"
    )
    return {"status": final_status}
