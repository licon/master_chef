"""Recipe outline, visual asset specification, and persisted manifest schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.timeline import StepTimeline

HeatLevel = Literal["none", "low", "medium", "high"]
IngredientGroupType = Literal["main", "side", "sauce"]


class IngredientItem(BaseModel):
    """Single checkable ingredient entry grouped by main/side/sauce."""

    id: str
    name: str
    amount: str
    group: IngredientGroupType


class RecipeStepSpec(BaseModel):
    """Structured cooking step definition produced by RecipePlanner."""

    step_index: int = Field(..., ge=1, alias="stepIndex")
    action_badge: str = Field(
        ..., max_length=2, alias="actionBadge", description="单字动作印章，如 腌/炒/爆"
    )
    title: str
    summary: str
    key_points: list[str] = Field(default_factory=list, alias="keyPoints")
    chef_tip: str = Field(default="", alias="chefTip", description="师傅叮嘱")
    heat_level: HeatLevel = Field(default="medium", alias="heatLevel")
    duration_label: str = Field(default="约 1 分钟", alias="durationLabel")
    interaction_intent: str = Field(
        ...,
        alias="interactionIntent",
        description="Semantic description of the single-click action on the 640x460 stage",
    )

    model_config = {"populate_by_name": True}


class RecipeOutline(BaseModel):
    """Initial structured recipe outline before SVG asset generation."""

    title: str
    subtitle: str = ""
    cuisine_tag: str = Field(default="家常风味", alias="cuisineTag")
    total_time_label: str = Field(default="约 20 分钟", alias="totalTimeLabel")
    ingredients: list[IngredientItem]
    steps: list[RecipeStepSpec] = Field(..., min_length=2, max_length=10)

    model_config = {"populate_by_name": True}


class VisualSpec(BaseModel):
    """Shared cross-step visual dictionary ensuring SVG consistency across parallel steps."""

    canvas_viewbox: str = Field(default="0 0 640 460", alias="canvasViewbox")
    primary_vessel: Literal["wok", "pot", "pan", "board_and_wok"] = Field(
        default="wok",
        alias="primaryVessel",
    )
    vessel_center: tuple[float, float] = Field(default=(320.0, 265.0), alias="vesselCenter")
    vessel_radius: float = Field(default=155.0, alias="vesselRadius")
    color_palette: dict[str, str] = Field(
        default_factory=dict,
        alias="colorPalette",
        description="Semantic ingredient/utensil name -> hex color mapping",
    )
    shared_layer_conventions: list[str] = Field(
        default_factory=list,
        alias="sharedLayerConventions",
    )

    model_config = {"populate_by_name": True}


class StepAssetBundle(BaseModel):
    """Generated and validated visual assets for a single step."""

    step_index: int = Field(..., alias="stepIndex")
    svg_url: str = Field(..., alias="svgUrl")
    timeline: StepTimeline
    python_code: str = Field(default="", alias="pythonCode")
    execution_ms: int = Field(default=0, alias="executionMs")
    retry_count: int = Field(default=0, alias="retryCount")

    model_config = {"populate_by_name": True}


class RecipeManifest(BaseModel):
    """Full persisted recipe package combining outline, visual spec, and ready step assets."""

    recipe_id: str = Field(..., alias="recipeId")
    source_prompt: str = Field(..., alias="sourcePrompt")
    status: Literal["generating", "completed", "partial_completed", "failed"] = "generating"
    is_preset: bool = Field(default=False, alias="isPreset")
    created_at: datetime = Field(..., alias="createdAt")
    outline: RecipeOutline
    visual_spec: VisualSpec | None = Field(default=None, alias="visualSpec")
    step_assets: dict[int, StepAssetBundle] = Field(default_factory=dict, alias="stepAssets")

    model_config = {"populate_by_name": True}


class RecipeSummary(BaseModel):
    """Lightweight item returned in recipe history / preset listings."""

    recipe_id: str = Field(..., alias="recipeId")
    title: str
    subtitle: str = ""
    step_count: int = Field(..., alias="stepCount")
    status: str
    is_preset: bool = Field(default=False, alias="isPreset")
    created_at: datetime = Field(..., alias="createdAt")

    model_config = {"populate_by_name": True}
