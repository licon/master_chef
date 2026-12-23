"""Server-Sent Events (SSE) request, resume, checkpoint, and streaming event contracts."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SSEEventType = Literal[
    "session_created",
    "node_status",
    "metrics_updated",
    "recipe_outline_ready",
    "visual_spec_ready",
    "step_code_generated",
    "step_sandbox_error",
    "step_asset_ready",
    "generation_completed",
    "generation_failed",
]


class GenerateRecipeRequest(BaseModel):
    """User request payload for one-sentence interactive recipe generation."""

    prompt: str = Field(..., min_length=2, max_length=300, description="一句话菜谱需求")


class ResumeRecipeRequest(BaseModel):
    """Optional configuration when resuming an interrupted or partial recipe build."""

    retry_fallback_steps: bool = Field(
        default=True,
        alias="retryFallbackSteps",
        description="Whether to regenerate steps that previously degraded to fallback templates",
    )

    model_config = {"populate_by_name": True}


class CheckpointSummary(BaseModel):
    """Inspection summary of a persisted LangGraph superstep checkpoint."""

    checkpoint_id: str = Field(..., alias="checkpointId")
    step: int = -1
    next_nodes: list[str] = Field(default_factory=list, alias="nextNodes")
    created_at: str | None = Field(default=None, alias="createdAt")
    status: str = ""
    has_outline: bool = Field(default=False, alias="hasOutline")
    has_visual_spec: bool = Field(default=False, alias="hasVisualSpec")
    completed_step_indices: list[int] = Field(default_factory=list, alias="completedStepIndices")

    model_config = {"populate_by_name": True}


class SSEEnvelope(BaseModel):
    """Standardized JSON envelope serialized into each SSE `data:` frame."""

    event: SSEEventType
    recipe_id: str = Field(..., alias="recipeId")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}
