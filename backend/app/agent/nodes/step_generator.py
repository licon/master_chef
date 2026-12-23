"""Node 3: StepGenerator — parallel Python SVG codegen + restricted sandbox + self-healing retry."""

from typing import Any

from app.agent.state import StepGenerationWorkerState


async def generate_step_asset_node(worker_state: StepGenerationWorkerState) -> dict[str, Any]:
    """Generate Python drawing code, run inside SandboxRunner, and auto-retry on validation errors.

    Returns `{'completed_steps': [StepAssetBundle(...)]}` to merge into `RecipeGraphState`.
    """
    _ = worker_state["step_spec"]
    raise NotImplementedError("StepGenerator codegen & sandbox loop is scheduled for Milestone 3")
