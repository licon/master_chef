"""Deterministic drawsvg fallback generator ensuring retry exhaustion never blocks a recipe."""

import math
from pathlib import Path

import drawsvg as draw

from app.sandbox.validator import validate_step_artifacts
from app.schemas.recipe import HeatLevel, RecipeStepSpec, StepScenePlan, VisualSpec
from app.schemas.timeline import (
    AmbientLayerLoop,
    HotspotAnchor,
    LayerAnimationTrack,
    LayerKeyframe,
    StepHotspot,
    StepTimeline,
)

_HEAT_GLOW_COLORS: dict[HeatLevel, tuple[str, float]] = {
    "none": ("#2C211B", 0.45),
    "low": ("#6E2E14", 0.65),
    "medium": ("#9E3516", 0.80),
    "high": ("#C63A1C", 0.95),
}

_DEFAULT_INGREDIENT_COLORS = ("#E2A326", "#C63A1C", "#D98A3C", "#3F7A31", "#E8C382")


def _pick_palette_colors(visual_spec: VisualSpec | None) -> list[str]:
    """Extract clean hex colors from VisualSpec or fall back to warm culinary tokens."""
    colors: list[str] = []
    if visual_spec and visual_spec.color_palette:
        for val in visual_spec.color_palette.values():
            candidate = val.strip()
            if candidate.startswith("#") and len(candidate) in {4, 7}:
                if candidate.upper() not in {"#1B1412", "#2A1D17"}:
                    colors.append(candidate)
    if len(colors) < 3:
        colors.extend(_DEFAULT_INGREDIENT_COLORS)
    return colors[:6]


def generate_fallback_step_artifacts(
    *,
    work_dir: Path,
    step_spec: RecipeStepSpec,
    visual_spec: VisualSpec | None = None,
    scene_plan: StepScenePlan | None = None,
) -> tuple[Path, Path, StepTimeline, str]:
    """Render a guaranteed-valid Ink-Wok stage `scene.svg` and `timeline.json` via drawsvg."""
    work_dir.mkdir(parents=True, exist_ok=True)
    svg_path = work_dir / "scene.svg"
    timeline_path = work_dir / "timeline.json"

    cx, cy = visual_spec.vessel_center if visual_spec else (320.0, 265.0)
    cx = max(200.0, min(440.0, cx))
    cy = max(210.0, min(310.0, cy))
    radius = visual_spec.vessel_radius if visual_spec else 150.0
    radius = max(110.0, min(175.0, radius))
    vessel_type = visual_spec.primary_vessel if visual_spec else "wok"
    colors = _pick_palette_colors(visual_spec)

    hotspot_layer_id = scene_plan.hotspot.target_layer_id if scene_plan else "layer_action_bowl"
    hotspot_label = (
        scene_plan.hotspot.label
        if scene_plan
        else (step_spec.interaction_intent[:26] or f"点击执行：{step_spec.title}")
    )
    anchor_x = scene_plan.hotspot.anchor.x if scene_plan else 492.0
    anchor_y = scene_plan.hotspot.anchor.y if scene_plan else 132.0
    anchor_r = scene_plan.hotspot.anchor.radius if scene_plan else 46.0

    d = draw.Drawing(640, 460, origin=(0, 0))

    # Stage backdrop & warm radial stove glow
    glow_color, glow_opacity = _HEAT_GLOW_COLORS.get(step_spec.heat_level, ("#9E3516", 0.8))
    stage_glow = draw.RadialGradient(cx, cy + 35, radius * 1.45)
    stage_glow.add_stop(0.0, glow_color, glow_opacity)
    stage_glow.add_stop(1.0, "#1B1412", 0.0)
    d.append(draw.Rectangle(0, 0, 640, 460, fill="#1B1412"))
    d.append(draw.Rectangle(0, 0, 640, 460, fill=stage_glow))

    # Stove ring / counter lines
    d.append(draw.Line(48, 395, 592, 395, stroke="#3A2A22", stroke_width=2, opacity=0.7))

    # Ambient flame or steam layer
    ambient_specs: list[AmbientLayerLoop] = []
    flame_group = draw.Group(id="layer_flame")
    if step_spec.heat_level != "none":
        flame_count = {"low": 5, "medium": 7, "high": 9}.get(step_spec.heat_level, 7)
        spread = radius * 0.72
        for idx in range(flame_count):
            ratio = (idx / max(1, flame_count - 1)) - 0.5
            fx = cx + ratio * spread * 1.5
            fy = cy + radius * 0.66 - abs(ratio) * 18
            fh = 24 + (1.0 - abs(ratio)) * (22 if step_spec.heat_level == "high" else 14)
            p = draw.Path(fill="#E2A326" if idx % 2 == 0 else "#C63A1C", opacity=0.88)
            p.M(fx - 10, fy).Q(fx, fy - fh, fx + 10, fy).Q(fx, fy + 6, fx - 10, fy).Z()
            flame_group.append(p)
        ambient_specs.append(
            AmbientLayerLoop(
                layerId="layer_flame",
                loopType="pulse",
                scaleRange=(0.95, 1.06),
                opacityRange=(0.82, 1.0),
                periodSec=0.75 if step_spec.heat_level == "high" else 1.05,
            )
        )
    else:
        for idx in range(3):
            sx = cx - 36 + idx * 36
            sy = cy - 75
            steam_path = draw.Path(fill="none", stroke="#FFF8EA", stroke_width=2.5, opacity=0.28)
            steam_path.M(sx, sy + 24).Q(sx - 10, sy + 8, sx + 4, sy - 8).Q(
                sx + 14, sy - 22, sx, sy - 38
            )
            flame_group.append(steam_path)
        ambient_specs.append(
            AmbientLayerLoop(
                layerId="layer_flame",
                loopType="float",
                scaleRange=(0.98, 1.03),
                opacityRange=(0.45, 0.85),
                periodSec=1.6,
            )
        )
    d.append(flame_group)

    # Primary cooking vessel (Wok / Board)
    vessel_group = draw.Group(id="layer_vessel")
    if vessel_type == "board_and_wok" and step_spec.heat_level == "none":
        vessel_group.append(
            draw.Rectangle(
                cx - 145,
                cy - 88,
                290,
                176,
                rx=18,
                ry=18,
                fill="#7A5230",
                stroke="#C9B79C",
                stroke_width=3,
            )
        )
        vessel_group.append(
            draw.Rectangle(
                cx - 132,
                cy - 76,
                264,
                152,
                rx=12,
                ry=12,
                fill="#8E623B",
                opacity=0.85,
            )
        )
    else:
        wok_grad = draw.RadialGradient(cx - 22, cy - 18, radius)
        wok_grad.add_stop(0.0, "#382923", 1.0)
        wok_grad.add_stop(0.75, "#241915", 1.0)
        wok_grad.add_stop(1.0, "#17100E", 1.0)
        # Wok ears / handle
        vessel_group.append(
            draw.Rectangle(
                cx - radius - 26,
                cy - 14,
                28,
                28,
                rx=8,
                ry=8,
                fill="none",
                stroke="#6E584B",
                stroke_width=5,
            )
        )
        vessel_group.append(
            draw.Line(
                cx + radius - 4,
                cy + 10,
                cx + radius + 68,
                cy + 34,
                stroke="#7A5230",
                stroke_width=14,
                stroke_linecap="round",
            )
        )
        vessel_group.append(
            draw.Ellipse(
                cx,
                cy,
                radius,
                radius * 0.72,
                fill=wok_grad,
                stroke="#6E584B",
                stroke_width=5,
            )
        )
        vessel_group.append(
            draw.Ellipse(
                cx,
                cy + 4,
                radius * 0.78,
                radius * 0.54,
                fill="none",
                stroke="#4A382F",
                stroke_width=2,
                opacity=0.7,
            )
        )
    d.append(vessel_group)

    # In-wok cooked ingredients layer (animates in when triggered)
    wok_food_id = "layer_wok_ingredients"
    wok_food_group = draw.Group(id=wok_food_id)
    wok_food_group.append(
        draw.Ellipse(cx, cy + 6, radius * 0.52, radius * 0.34, fill=colors[0], opacity=0.28)
    )
    for idx in range(12):
        angle = (idx / 12.0) * math.tau
        dist = 22 + (idx % 3) * 24
        ix = cx + math.cos(angle) * dist * 1.15
        iy = cy + math.sin(angle) * dist * 0.72
        c = colors[idx % len(colors)]
        if idx % 2 == 0:
            wok_food_group.append(
                draw.Rectangle(
                    ix - 11,
                    iy - 8,
                    22,
                    16,
                    rx=5,
                    ry=5,
                    fill=c,
                    stroke="#1B1412",
                    stroke_width=1.2,
                )
            )
        else:
            wok_food_group.append(
                draw.Circle(ix, iy, 8, fill=c, stroke="#1B1412", stroke_width=1.2)
            )
    d.append(wok_food_group)

    # Spatula / cooking utensil motion layer
    utensil_id = "layer_spatula"
    utensil_group = draw.Group(id=utensil_id)
    utensil_group.append(
        draw.Line(
            cx + 95,
            cy - 92,
            cx + 22,
            cy - 12,
            stroke="#C9B79C",
            stroke_width=6,
            stroke_linecap="round",
        )
    )
    spatula_head = draw.Path(fill="#D8CABB", stroke="#5A473D", stroke_width=1.5)
    spatula_head.M(cx + 26, cy - 18).L(cx - 4, cy + 6).L(cx + 14, cy + 20).L(cx + 36, cy - 6).Z()
    utensil_group.append(spatula_head)
    d.append(utensil_group)

    # Hotspot target layer (prep bowl / ingredient vessel ready to be clicked)
    hotspot_group = draw.Group(id=hotspot_layer_id)
    hotspot_group.append(
        draw.Ellipse(
            anchor_x,
            anchor_y + 6,
            42,
            26,
            fill="#FFF8EA",
            stroke="#C63A1C",
            stroke_width=3,
        )
    )
    for idx in range(5):
        ox = anchor_x - 18 + (idx % 3) * 16
        oy = anchor_y - 2 + (idx // 3) * 10
        hotspot_group.append(draw.Circle(ox, oy, 8, fill=colors[idx % len(colors)]))
    d.append(hotspot_group)

    # Ensure any extra planned layer IDs from scene_plan also exist as valid groups
    created_ids = {"layer_flame", "layer_vessel", wok_food_id, utensil_id, hotspot_layer_id}
    if scene_plan:
        for layer in scene_plan.layers:
            if layer.layer_id not in created_ids:
                extra = draw.Group(id=layer.layer_id)
                lx, ly = layer.rest_center
                fill_c = layer.primary_colors[0] if layer.primary_colors else colors[0]
                extra.append(draw.Circle(lx, ly, 10, fill=fill_c, opacity=0.85))
                d.append(extra)
                created_ids.add(layer.layer_id)

    d.save_svg(str(svg_path))

    dx_to_wok = round(cx - anchor_x, 1)
    dy_to_wok = round((cy - 24) - anchor_y, 1)

    tracks = [
        LayerAnimationTrack(
            layerId=hotspot_layer_id,
            ease="easeInOut",
            keyframes=[
                LayerKeyframe(at=0.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                LayerKeyframe(
                    at=0.38,
                    x=dx_to_wok,
                    y=dy_to_wok,
                    rotate=-32.0,
                    scale=0.95,
                    opacity=1.0,
                ),
                LayerKeyframe(
                    at=0.62,
                    x=dx_to_wok,
                    y=dy_to_wok + 12.0,
                    rotate=-42.0,
                    scale=0.85,
                    opacity=0.0,
                ),
            ],
        ),
        LayerAnimationTrack(
            layerId=wok_food_id,
            ease="easeOut",
            keyframes=[
                LayerKeyframe(at=0.0, x=0.0, y=-18.0, rotate=0.0, scale=0.72, opacity=0.25),
                LayerKeyframe(at=0.38, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                LayerKeyframe(at=0.72, x=-14.0, y=-8.0, rotate=8.0, scale=1.04, opacity=1.0),
                LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
            ],
        ),
        LayerAnimationTrack(
            layerId=utensil_id,
            ease="easeInOut",
            keyframes=[
                LayerKeyframe(at=0.0, x=24.0, y=-16.0, rotate=0.0, scale=1.0, opacity=0.85),
                LayerKeyframe(at=0.45, x=-22.0, y=14.0, rotate=-18.0, scale=1.0, opacity=1.0),
                LayerKeyframe(at=0.78, x=16.0, y=-6.0, rotate=12.0, scale=1.0, opacity=1.0),
                LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=0.95),
            ],
        ),
    ]

    timeline = StepTimeline(
        stepIndex=step_spec.step_index,
        canvasWidth=640,
        canvasHeight=460,
        defaultDurationSec=scene_plan.default_duration_sec if scene_plan else 3.6,
        ambientLayers=ambient_specs,
        hotspot=StepHotspot(
            targetLayerId=hotspot_layer_id,
            label=hotspot_label,
            anchor=HotspotAnchor(x=anchor_x, y=anchor_y, radius=anchor_r),
            highlightColor="#E2A326",
        ),
        tracks=tracks,
    )

    timeline_path.write_text(timeline.model_dump_json(by_alias=True, indent=2), encoding="utf-8")
    validated_timeline = validate_step_artifacts(
        svg_path,
        timeline_path,
        expected_step_index=step_spec.step_index,
    )

    fallback_code_summary = (
        "# Safe programmatic drawsvg fallback template\n"
        f"# Step {step_spec.step_index:02d}: [{step_spec.action_badge}] {step_spec.title}\n"
        "import drawsvg as draw\n"
        "d = draw.Drawing(640, 460, origin=(0, 0))\n"
        f"# Generated layers: {sorted(created_ids)}\n"
        "d.save_svg('scene.svg')\n"
    )
    return svg_path, timeline_path, validated_timeline, fallback_code_summary
