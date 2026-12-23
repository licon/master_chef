"""LangGraph global state and parallel step worker state definitions."""

import operator
from typing import Annotated, TypedDict

from app.schemas.recipe import RecipeOutline, RecipeStepSpec, StepAssetBundle, VisualSpec


class RecipeGraphState(TypedDict):
    """Top-level LangGraph state shared across sequential planning and parallel step fan-out."""

    recipe_id: str
    source_prompt: str
    outline: RecipeOutline | None
    visual_spec: VisualSpec | None
    completed_steps: Annotated[list[StepAssetBundle], operator.add]
    errors: Annotated[list[str], operator.add]
    status: str


class StepGenerationWorkerState(TypedDict):
    """Isolated worker payload dispatched via LangGraph `Send` API for each step."""

    recipe_id: str
    recipe_title: str
    step_spec: RecipeStepSpec
    visual_spec: VisualSpec
