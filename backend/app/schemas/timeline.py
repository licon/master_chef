"""Step-level SVG animation timeline and single-click hotspot contract."""

from typing import Literal

from pydantic import BaseModel, Field


class HotspotAnchor(BaseModel):
    """Canvas coordinates (in 640x460 space) for the interactive pulse indicator."""

    x: float = Field(..., ge=0, le=640)
    y: float = Field(..., ge=0, le=460)
    radius: float = Field(default=44.0, ge=16.0, le=160.0)


class StepHotspot(BaseModel):
    """Single clickable interactive target per cooking step."""

    target_layer_id: str = Field(..., alias="targetLayerId", pattern=r"^layer_[a-z0-9_]+$")
    label: str = Field(..., description="Action prompt shown on hover/idle, e.g. 点击鸡丁下锅滑炒")
    anchor: HotspotAnchor
    highlight_color: str = Field(default="#E2A326", alias="highlightColor")

    model_config = {"populate_by_name": True}


class LayerKeyframe(BaseModel):
    """Normalized keyframe state at normalized progress `at` in [0.0, 1.0]."""

    at: float = Field(..., ge=0.0, le=1.0)
    x: float = 0.0
    y: float = 0.0
    rotate: float = 0.0
    scale: float = 1.0
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)


class LayerAnimationTrack(BaseModel):
    """Framer Motion compatible keyframe track bound to an SVG `<g id='layer_*'>`."""

    layer_id: str = Field(..., alias="layerId", pattern=r"^layer_[a-z0-9_]+$")
    keyframes: list[LayerKeyframe] = Field(..., min_length=2)
    ease: Literal["linear", "easeIn", "easeOut", "easeInOut"] = "easeInOut"

    model_config = {"populate_by_name": True}


class AmbientLayerLoop(BaseModel):
    """Subtle idle/continuous ambient motion (e.g. stove flame flicker or steam)."""

    layer_id: str = Field(..., alias="layerId", pattern=r"^layer_[a-z0-9_]+$")
    loop_type: Literal["pulse", "float"] = Field(default="pulse", alias="loopType")
    scale_range: tuple[float, float] = Field(default=(0.96, 1.04), alias="scaleRange")
    opacity_range: tuple[float, float] = Field(default=(0.85, 1.0), alias="opacityRange")
    period_sec: float = Field(default=0.9, gt=0.1, alias="periodSec")

    model_config = {"populate_by_name": True}


class StepTimeline(BaseModel):
    """Complete animation and interaction descriptor emitted by the Python sandbox."""

    step_index: int = Field(..., ge=1, alias="stepIndex")
    canvas_width: int = Field(default=640, alias="canvasWidth")
    canvas_height: int = Field(default=460, alias="canvasHeight")
    default_duration_sec: float = Field(default=3.5, gt=0.5, le=20.0, alias="defaultDurationSec")
    ambient_layers: list[AmbientLayerLoop] = Field(default_factory=list, alias="ambientLayers")
    hotspot: StepHotspot
    tracks: list[LayerAnimationTrack] = Field(..., min_length=1)

    model_config = {"populate_by_name": True}
