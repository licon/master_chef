"""Recipe outline, visual asset specification, step sub-plan, and persisted manifest schemas."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.timeline import (
    AmbientLayerLoop,
    LayerAnimationTrack,
    LayerKeyframe,
    StepHotspot,
    StepTimeline,
)

HeatLevel = Literal["none", "low", "medium", "high"]
IngredientGroupType = Literal["main", "side", "sauce"]
PlannedLayerRole = Literal["vessel", "ambient", "hotspot_target", "animated_prop"]

_EMOJI_PATTERN = re.compile(
    "["
    "\U0001f600-\U0001f64f"
    "\U0001f300-\U0001f5ff"
    "\U0001f680-\U0001f6ff"
    "\U0001f900-\U0001f9ff"
    "\U0001fa70-\U0001faff"
    "\U0001f1e6-\U0001f1ff"
    "\u2600-\u26ff"
    "\u2700-\u27bf"
    "\ufe0f"
    "\u200d"
    "]+",
    flags=re.UNICODE,
)


def strip_emoji(text: str) -> str:
    """Remove emoji characters while preserving CJK, Latin, digits, and standard punctuation."""
    return _EMOJI_PATTERN.sub("", text).strip()


def contains_emoji(text: str) -> bool:
    """Return True if the string contains disallowed emoji code points."""
    return bool(_EMOJI_PATTERN.search(text))


class IngredientItem(BaseModel):
    """Single checkable ingredient entry grouped by main/side/sauce."""

    id: str
    name: str
    amount: str
    group: IngredientGroupType

    @field_validator("name", "amount", mode="before")
    @classmethod
    def _clean_text(cls, value: object) -> object:
        if isinstance(value, str):
            return strip_emoji(value)
        return value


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

    @field_validator("action_badge", mode="before")
    @classmethod
    def _clean_badge(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = strip_emoji(value)
            return (cleaned[:2] if cleaned else "烹").strip()
        return value

    @field_validator(
        "title", "summary", "chef_tip", "duration_label", "interaction_intent", mode="before"
    )
    @classmethod
    def _clean_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return strip_emoji(value)
        return value

    @field_validator("key_points", mode="before")
    @classmethod
    def _clean_key_points(cls, value: object) -> object:
        if isinstance(value, list):
            return [strip_emoji(str(item)) for item in value if strip_emoji(str(item))]
        return value


class RecipeOutline(BaseModel):
    """Initial structured recipe outline before SVG asset generation."""

    title: str
    subtitle: str = ""
    cuisine_tag: str = Field(default="家常风味", alias="cuisineTag")
    total_time_label: str = Field(default="约 20 分钟", alias="totalTimeLabel")
    ingredients: list[IngredientItem]
    steps: list[RecipeStepSpec] = Field(..., min_length=2, max_length=10)

    model_config = {"populate_by_name": True}

    @field_validator("title", "subtitle", "cuisine_tag", "total_time_label", mode="before")
    @classmethod
    def _clean_header_fields(cls, value: object) -> object:
        if isinstance(value, str):
            return strip_emoji(value)
        return value

    @model_validator(mode="after")
    def _normalize_indices_and_ids(self) -> "RecipeOutline":
        for idx, step in enumerate(self.steps, start=1):
            step.step_index = idx
        seen_ids: set[str] = set()
        for idx, ing in enumerate(self.ingredients, start=1):
            candidate = ing.id.strip() if ing.id else f"ing_{idx:02d}"
            if not candidate or candidate in seen_ids:
                candidate = f"ing_{idx:02d}"
            ing.id = candidate
            seen_ids.add(candidate)
        return self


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


class PlannedLayerSpec(BaseModel):
    """Pre-planned SVG `<g id='layer_*'>` specification locked before Python codegen."""

    layer_id: str = Field(..., alias="layerId", pattern=r"^layer_[a-z0-9_]+$")
    role: PlannedLayerRole = "animated_prop"
    visual_elements: str = Field(
        ..., alias="visualElements", description="该图层包含的纯矢量几何图形与质感描述"
    )
    primary_colors: list[str] = Field(default_factory=list, alias="primaryColors")
    rest_center: tuple[float, float] = Field(
        default=(320.0, 265.0), alias="restCenter", description="640x460 画布初始中心坐标"
    )

    model_config = {"populate_by_name": True}

    @field_validator("visual_elements", mode="before")
    @classmethod
    def _clean_desc(cls, value: object) -> object:
        if isinstance(value, str):
            return strip_emoji(value)
        return value


class PlannedMotionBeat(BaseModel):
    """Planned keyframe choreography for an animated layer."""

    layer_id: str = Field(..., alias="layerId", pattern=r"^layer_[a-z0-9_]+$")
    ease: Literal["linear", "easeIn", "easeOut", "easeInOut"] = "easeInOut"
    keyframes: list[LayerKeyframe] = Field(..., min_length=2)

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _sort_keyframes(self) -> "PlannedMotionBeat":
        self.keyframes = sorted(self.keyframes, key=lambda kf: kf.at)
        return self


class StepScenePlan(BaseModel):
    """Per-step visual composition & choreography sub-plan produced before code execution."""

    step_index: int = Field(..., ge=1, alias="stepIndex")
    scene_overview: str = Field(..., alias="sceneOverview")
    static_backdrop_notes: str = Field(default="", alias="staticBackdropNotes")
    layers: list[PlannedLayerSpec] = Field(..., min_length=2, max_length=12)
    hotspot: StepHotspot
    ambient_layers: list[AmbientLayerLoop] = Field(default_factory=list, alias="ambientLayers")
    motion_beats: list[PlannedMotionBeat] = Field(..., min_length=1, alias="motionBeats")
    default_duration_sec: float = Field(default=3.6, gt=0.5, le=20.0, alias="defaultDurationSec")

    model_config = {"populate_by_name": True}

    @field_validator("scene_overview", "static_backdrop_notes", mode="before")
    @classmethod
    def _clean_plan_text(cls, value: object) -> object:
        if isinstance(value, str):
            return strip_emoji(value)
        return value

    @model_validator(mode="after")
    def _validate_layer_references(self) -> "StepScenePlan":
        self.hotspot.label = strip_emoji(self.hotspot.label)
        known_ids = {layer.layer_id for layer in self.layers}
        sorted_known = sorted(known_ids)
        if self.hotspot.target_layer_id not in known_ids:
            raise ValueError(
                f"Planned hotspot target '{self.hotspot.target_layer_id}' "
                f"not found in layers {sorted_known}"
            )
        for beat in self.motion_beats:
            if beat.layer_id not in known_ids:
                raise ValueError(
                    f"Planned motion layer '{beat.layer_id}' not found in layers {sorted_known}"
                )
        for amb in self.ambient_layers:
            if amb.layer_id not in known_ids:
                raise ValueError(
                    f"Planned ambient layer '{amb.layer_id}' not found in layers {sorted_known}"
                )
        return self

    def to_step_timeline(self) -> StepTimeline:
        """Convert this locked StepScenePlan into a canonical StepTimeline."""
        return StepTimeline(
            stepIndex=self.step_index,
            canvasWidth=640,
            canvasHeight=460,
            defaultDurationSec=self.default_duration_sec,
            ambientLayers=self.ambient_layers,
            hotspot=self.hotspot,
            tracks=[
                LayerAnimationTrack(
                    layerId=beat.layer_id,
                    keyframes=beat.keyframes,
                    ease=beat.ease,
                )
                for beat in self.motion_beats
            ],
        )


class StepAssetBundle(BaseModel):
    """Generated and validated visual assets for a single step."""

    step_index: int = Field(..., alias="stepIndex")
    svg_url: str = Field(..., alias="svgUrl")
    timeline: StepTimeline
    scene_plan: StepScenePlan | None = Field(default=None, alias="scenePlan")
    python_code: str = Field(default="", alias="pythonCode")
    execution_ms: int = Field(default=0, alias="executionMs")
    retry_count: int = Field(default=0, alias="retryCount")
    is_fallback: bool = Field(default=False, alias="isFallback")

    model_config = {"populate_by_name": True}


class GenerationMetrics(BaseModel):
    """Cumulative wall-clock duration and LLM token consumption for a recipe build."""

    elapsed_ms: int = Field(default=0, ge=0, alias="elapsedMs")
    input_tokens: int = Field(default=0, ge=0, alias="inputTokens")
    output_tokens: int = Field(default=0, ge=0, alias="outputTokens")
    total_tokens: int = Field(default=0, ge=0, alias="totalTokens")
    llm_calls: int = Field(default=0, ge=0, alias="llmCalls")
    is_estimated: bool = Field(default=False, alias="isEstimated")

    model_config = {"populate_by_name": True}


class RecipeManifest(BaseModel):
    """Full persisted recipe package combining outline, visual spec, and ready step assets."""

    recipe_id: str = Field(..., alias="recipeId")
    owner_id: str | None = Field(default=None, alias="ownerId")
    source_prompt: str = Field(..., alias="sourcePrompt")
    status: Literal["generating", "completed", "partial_completed", "failed"] = "generating"
    is_preset: bool = Field(default=False, alias="isPreset")
    created_at: datetime = Field(..., alias="createdAt")
    outline: RecipeOutline
    visual_spec: VisualSpec | None = Field(default=None, alias="visualSpec")
    step_assets: dict[int, StepAssetBundle] = Field(default_factory=dict, alias="stepAssets")
    metrics: GenerationMetrics | None = Field(default=None, alias="metrics")

    model_config = {"populate_by_name": True}


class RecipeManifestResponse(RecipeManifest):
    """Public HTTP response model stripping raw `ownerId` while exposing viewer ownership."""

    owner_id: str | None = Field(default=None, alias="ownerId", exclude=True)
    is_owner: bool = Field(default=False, alias="isOwner")

    @classmethod
    def from_manifest(
        cls,
        manifest: RecipeManifest,
        viewer_client_id: str | None,
    ) -> "RecipeManifestResponse":
        """Build a public manifest payload that never exposes another user's raw client UUID."""
        owned = (
            not manifest.is_preset
            and viewer_client_id is not None
            and manifest.owner_id is not None
            and manifest.owner_id == viewer_client_id
        )
        return cls(
            recipe_id=manifest.recipe_id,
            owner_id=None,
            is_owner=owned,
            source_prompt=manifest.source_prompt,
            status=manifest.status,
            is_preset=manifest.is_preset,
            created_at=manifest.created_at,
            outline=manifest.outline,
            visual_spec=manifest.visual_spec,
            step_assets=manifest.step_assets,
            metrics=manifest.metrics,
        )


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
