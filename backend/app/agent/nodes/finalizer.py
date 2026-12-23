"""Node 4: Finalizer — aggregates completed step assets, persists manifest, and updates SQLite."""

import shutil
import time
from typing import Any, Literal

from app.agent.runtime import get_runtime
from app.agent.state import RecipeGraphState
from app.config import settings
from app.schemas.recipe import StepAssetBundle


async def finalize_recipe_node(state: RecipeGraphState) -> dict[str, Any]:
    """Aggregate all `completed_steps`, persist final `manifest.json`, and finalize status."""
    recipe_id = state["recipe_id"]
    runtime = get_runtime(recipe_id)
    started = time.perf_counter()

    await runtime.emit(
        "node_status",
        {"node": "finalizer", "status": "started"},
    )

    outline = state.get("outline")
    expected_count = len(outline.steps) if outline is not None else 0

    # Merge any pre-existing persisted assets (e.g. from resume runs) with newly completed steps
    merged_by_index: dict[int, StepAssetBundle] = {}
    persisted = await runtime.repository.load_manifest(recipe_id)
    if persisted is not None:
        merged_by_index.update(persisted.step_assets)

    for bundle in state.get("completed_steps", []):
        existing = merged_by_index.get(bundle.step_index)
        if existing is None or existing.is_fallback or not bundle.is_fallback:
            merged_by_index[bundle.step_index] = bundle

    ready_count = len(merged_by_index)
    any_fallback = any(b.is_fallback for b in merged_by_index.values())

    final_status: Literal["completed", "partial_completed", "failed"]
    if expected_count == 0 or ready_count == 0:
        final_status = "failed"
    elif ready_count >= expected_count and not any_fallback:
        final_status = "completed"
    else:
        final_status = "partial_completed"

    ordered_bundles = [merged_by_index[idx] for idx in sorted(merged_by_index)]
    await runtime.repository.finalize_manifest(
        recipe_id,
        final_status,
        ordered_bundles,
        metrics=runtime.snapshot_metrics(),
    )

    recipe_tmp_dir = settings.sandbox_tmp_dir / recipe_id
    if recipe_tmp_dir.exists():
        shutil.rmtree(recipe_tmp_dir, ignore_errors=True)

    duration_ms = int((time.perf_counter() - started) * 1000)
    await runtime.emit(
        "node_status",
        {
            "node": "finalizer",
            "status": "completed",
            "durationMs": duration_ms,
            "finalStatus": final_status,
            "readySteps": ready_count,
            "totalSteps": expected_count,
        },
    )

    return {"status": final_status}
