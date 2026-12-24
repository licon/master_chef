"""LangGraph global state and per-step Plan-then-Execute subgraph state definitions."""

import operator
from typing import Annotated, TypedDict

from app.schemas.recipe import (
    RecipeOutline,
    RecipeStepSpec,
    StepAssetBundle,
    StepScenePlan,
    VisualSpec,
)
from app.schemas.timeline import StepTimeline


class RecipeGraphState(TypedDict, total=False):
    """Top-level LangGraph state serialized at every superstep by the SQLite checkpointer."""

    recipe_id: str
    owner_id: str | None
    source_prompt: str
    outline: RecipeOutline | None
    visual_spec: VisualSpec | None
    target_step_indices: list[int]
    completed_steps: Annotated[list[StepAssetBundle], operator.add]
    errors: Annotated[list[str], operator.add]
    status: str


class StepWorkerOutputState(TypedDict, total=False):
    """Explicit subgraph output schema containing only reducer channels merged into parent state."""

    completed_steps: Annotated[list[StepAssetBundle], operator.add]
    errors: Annotated[list[str], operator.add]


class StepWorkerState(TypedDict, total=False):
    """Isolated per-step subgraph state dispatched via LangGraph `Send` API."""

    # Inputs from parent fan-out (prefixed to avoid LastValue collisions with parent state)
    worker_recipe_id: str
    worker_recipe_title: str
    worker_step_spec: RecipeStepSpec
    worker_visual_spec: VisualSpec
    force_regenerate: bool

    # Subgraph checkpointed intermediate fields
    scene_plan: StepScenePlan | None
    attempt: int
    max_attempts: int
    current_code: str
    last_error_stage: str | None
    last_error: str | None
    validated_svg_path: str | None
    validated_timeline: StepTimeline | None
    execution_ms: int
    is_fallback: bool
    reused_bundle: StepAssetBundle | None

    # Shared reducer outputs merged back into RecipeGraphState
    completed_steps: Annotated[list[StepAssetBundle], operator.add]
    errors: Annotated[list[str], operator.add]
