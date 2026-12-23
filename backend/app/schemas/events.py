"""Server-Sent Events (SSE) request and streaming event contracts."""

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SSEEventType = Literal[
    "session_created",
    "node_status",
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


class SSEEnvelope(BaseModel):
    """Standardized JSON envelope serialized into each SSE `data:` frame."""

    event: SSEEventType
    recipe_id: str = Field(..., alias="recipeId")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)

    model_config = {"populate_by_name": True}
