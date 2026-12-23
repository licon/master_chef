"""Unit and security tests for the 3-layer restricted Python sandbox and fallback engine."""

import json
import os
import re
from pathlib import Path

import pytest

from app.agent.prompts.templates import STEP_CODER_SYSTEM_PROMPT
from app.sandbox.ast_guard import ASTSecurityViolationError, audit_python_code
from app.sandbox.fallback import generate_fallback_step_artifacts
from app.sandbox.local_runner import LocalSubprocessSandboxRunner
from app.sandbox.validator import (
    ArtifactValidationError,
    sanitize_svg_file,
    validate_step_artifacts,
)
from app.schemas.recipe import (
    PlannedLayerSpec,
    PlannedMotionBeat,
    RecipeStepSpec,
    StepScenePlan,
    VisualSpec,
)
from app.schemas.timeline import HotspotAnchor, LayerKeyframe, StepHotspot

VALID_DRAWSVG_SCRIPT = """\
import json
import math
import drawsvg as draw

d = draw.Drawing(640, 460, origin=(0, 0))
d.append(draw.Rectangle(0, 0, 640, 460, fill="#1B1412"))

g_flame = draw.Group(id="layer_flame")
g_flame.append(draw.Circle(320, 350, 18, fill="#E2A326"))
d.append(g_flame)

g_bowl = draw.Group(id="layer_chili_bowl")
g_bowl.append(draw.Ellipse(490, 130, 42, 24, fill="#FFF8EA", stroke="#C63A1C", stroke_width=3))
d.append(g_bowl)

g_wok = draw.Group(id="layer_wok_food")
g_wok.append(draw.Circle(320, 265, 35, fill="#D8893E"))
d.append(g_wok)

d.save_svg("scene.svg")

timeline = {
    "stepIndex": 1,
    "canvasWidth": 640,
    "canvasHeight": 460,
    "defaultDurationSec": 3.5,
    "ambientLayers": [
        {
            "layerId": "layer_flame",
            "loopType": "pulse",
            "scaleRange": [0.95, 1.05],
            "opacityRange": [0.85, 1.0],
            "periodSec": 0.8,
        }
    ],
    "hotspot": {
        "targetLayerId": "layer_chili_bowl",
        "label": "点击辣椒碗入锅煸香",
        "anchor": {"x": 490, "y": 130, "radius": 44},
        "highlightColor": "#E2A326",
    },
    "tracks": [
        {
            "layerId": "layer_chili_bowl",
            "ease": "easeInOut",
            "keyframes": [
                {"at": 0.0, "x": 0, "y": 0, "rotate": 0, "scale": 1.0, "opacity": 1.0},
                {"at": 0.5, "x": -160, "y": 120, "rotate": -35, "scale": 0.95, "opacity": 0.0},
            ],
        },
        {
            "layerId": "layer_wok_food",
            "ease": "easeOut",
            "keyframes": [
                {"at": 0.0, "x": 0, "y": 0, "rotate": 0, "scale": 0.7, "opacity": 0.2},
                {"at": 1.0, "x": 0, "y": 0, "rotate": 0, "scale": 1.0, "opacity": 1.0},
            ],
        },
    ],
}

with open("timeline.json", "w", encoding="utf-8") as f:
    json.dump(timeline, f, ensure_ascii=False)
"""


def test_ast_guard_allows_safe_drawsvg_script() -> None:
    audit_python_code(VALID_DRAWSVG_SCRIPT)


@pytest.mark.parametrize(
    "bad_code,expected_phrase",
    [
        ("import os\n", "Disallowed import module: 'os'"),
        ("from subprocess import Popen\n", "Disallowed import-from module: 'subprocess'"),
        ("from . import helper\n", "Relative imports are forbidden"),
        ("eval('1 + 1')\n", "Forbidden builtin call: 'eval()'"),
        ("x = ().__class__\n", "Access to dunder attribute '__class__'"),
        ("from pathlib import Path\nPath('a').unlink()\n", "Forbidden filesystem method call"),
        ("import drawsvg as d\nd.Drawing(640,460).save_png('x.png')\n", "save_png"),
        ("open('/etc/passwd', 'r')\n", "Absolute or home path"),
        ("open('../.env', 'r')\n", "Parent directory traversal"),
    ],
)
def test_ast_guard_blocks_unsafe_constructs(bad_code: str, expected_phrase: str) -> None:
    with pytest.raises(ASTSecurityViolationError, match=re.escape(expected_phrase)):
        audit_python_code(bad_code)


def test_validator_blocks_xss_bitmaps_emojis_and_missing_layers(tmp_path: Path) -> None:
    svg_file = tmp_path / "scene.svg"
    tl_file = tmp_path / "timeline.json"

    base_tl = {
        "stepIndex": 2,
        "canvasWidth": 640,
        "canvasHeight": 460,
        "defaultDurationSec": 3.0,
        "ambientLayers": [],
        "hotspot": {
            "targetLayerId": "layer_bowl",
            "label": "点击倒料",
            "anchor": {"x": 300, "y": 200, "radius": 40},
            "highlightColor": "#E2A326",
        },
        "tracks": [
            {
                "layerId": "layer_bowl",
                "ease": "linear",
                "keyframes": [
                    {"at": 0.0, "x": 0, "y": 0},
                    {"at": 1.0, "x": 10, "y": 10},
                ],
            }
        ],
    }
    tl_file.write_text(json.dumps(base_tl, ensure_ascii=False), encoding="utf-8")

    # 1. Wrong viewBox
    svg_file.write_text('<svg viewBox="0 0 500 500"><g id="layer_bowl"/></svg>', encoding="utf-8")
    with pytest.raises(ArtifactValidationError, match="viewBox"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 2. Inline <script> XSS
    svg_file.write_text(
        '<svg viewBox="0 0 640 460"><script>alert(1)</script><g id="layer_bowl"/></svg>',
        encoding="utf-8",
    )
    with pytest.raises(ArtifactValidationError, match="Forbidden SVG tag '<script>'"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 3. Inline onclick event
    svg_file.write_text(
        '<svg viewBox="0 0 640 460"><g id="layer_bowl" onclick="alert(1)"/></svg>',
        encoding="utf-8",
    )
    with pytest.raises(ArtifactValidationError, match="Forbidden inline event attribute"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 4. External bitmap <image>
    svg_file.write_text(
        '<svg viewBox="0 0 640 460">'
        '<image href="https://example.com/a.png"/><g id="layer_bowl"/></svg>',
        encoding="utf-8",
    )
    with pytest.raises(ArtifactValidationError, match="Forbidden SVG tag '<image>'"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 5. Emoji inside SVG text node
    svg_file.write_text(
        '<svg viewBox="0 0 640 460"><g id="layer_bowl"><text>鸡丁🍗</text></g></svg>',
        encoding="utf-8",
    )
    with pytest.raises(ArtifactValidationError, match="Emoji"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 6. Missing layer ID diagnostic reports available layer_* IDs
    svg_file.write_text(
        '<svg viewBox="0 0 640.0 460.0"><g id="layer_other_item"/></svg>',
        encoding="utf-8",
    )
    with pytest.raises(ArtifactValidationError, match="layer_other_item"):
        validate_step_artifacts(svg_file, tl_file, expected_step_index=2)

    # 7. Valid float viewBox gets normalized to "0 0 640 460" during sanitize_svg_file
    svg_file.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640.0 460.0">'
        '<g id="layer_bowl"/></svg>',
        encoding="utf-8",
    )
    validated = validate_step_artifacts(svg_file, tl_file, expected_step_index=2)
    assert validated.step_index == 2
    out_svg = tmp_path / "sanitized.svg"
    sanitize_svg_file(svg_file, out_svg)
    assert 'viewBox="0 0 640 460"' in out_svg.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_local_sandbox_runner_executes_valid_drawsvg(tmp_path: Path) -> None:
    runner = LocalSubprocessSandboxRunner(base_tmp_dir=tmp_path / "sb", timeout_sec=10)
    res = await runner.execute_step_script(
        recipe_id="rcp_test_ok",
        step_index=1,
        attempt=1,
        python_code=VALID_DRAWSVG_SCRIPT,
        required_layer_ids={"layer_chili_bowl"},
    )
    assert res.success is True
    assert res.svg_path is not None and res.svg_path.exists()
    assert res.timeline is not None
    assert res.timeline.hotspot.target_layer_id == "layer_chili_bowl"


@pytest.mark.asyncio
async def test_local_sandbox_blocks_runtime_dynamic_path_escape_and_env_leak(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-super-secret-host-token")
    outside_secret = tmp_path / "secret.txt"
    outside_secret.write_text("TOP_SECRET_DATA", encoding="utf-8")

    runner = LocalSubprocessSandboxRunner(base_tmp_dir=tmp_path / "sb", timeout_sec=6)

    # Dynamically build parent traversal string at runtime to test Layer 2 sys.addaudithook
    escape_write_code = """\
parent = ".." + "/" + ".." + "/" + "escaped.txt"
with open(parent, "w", encoding="utf-8") as f:
    f.write("pwned")
"""
    write_res = await runner.execute_step_script(
        recipe_id="rcp_escape",
        step_index=1,
        attempt=1,
        python_code=escape_write_code,
    )
    assert write_res.success is False
    assert write_res.error_stage == "runtime_error"
    assert "Sandbox denied file write" in write_res.stderr
    assert not (tmp_path / "sb" / "escaped.txt").exists()

    # Dynamically attempt to read outside secret file
    escape_read_code = f"""\
target = chr(47) + {str(outside_secret).lstrip("/")!r}
with open(target, "r", encoding="utf-8") as f:
    print(f.read())
"""
    read_res = await runner.execute_step_script(
        recipe_id="rcp_read_escape",
        step_index=1,
        attempt=1,
        python_code=escape_read_code,
    )
    assert read_res.success is False
    assert read_res.error_stage == "runtime_error"
    assert "Sandbox denied file read" in read_res.stderr
    assert "TOP_SECRET_DATA" not in read_res.stdout
    assert os.environ["LLM_API_KEY"] == "sk-super-secret-host-token"


@pytest.mark.asyncio
async def test_local_sandbox_enforces_wall_clock_timeout(tmp_path: Path) -> None:
    runner = LocalSubprocessSandboxRunner(base_tmp_dir=tmp_path / "sb", timeout_sec=1)
    infinite_loop_code = """\
import math
x = 0.0
while True:
    x += math.sin(1.0)
"""
    res = await runner.execute_step_script(
        recipe_id="rcp_timeout",
        step_index=1,
        attempt=1,
        python_code=infinite_loop_code,
    )
    assert res.success is False
    assert res.error_stage == "timeout"


def test_fallback_generator_produces_valid_plan_aware_artifacts(tmp_path: Path) -> None:
    step = RecipeStepSpec(
        stepIndex=3,
        actionBadge="爆",
        title="猛火爆香葱姜",
        summary="下入葱姜猛火爆香。",
        keyPoints=["猛火快翻"],
        chefTip="十秒出香",
        heatLevel="high",
        durationLabel="约 15 秒",
        interactionIntent="点击葱姜碟投入铁锅爆香",
    )
    visual = VisualSpec(
        primaryVessel="wok",
        vesselCenter=(320.0, 265.0),
        vesselRadius=152.0,
        colorPalette={"scallion": "#3F7A31", "ginger": "#E2A326"},
    )
    plan = StepScenePlan(
        stepIndex=3,
        sceneOverview="爆香分镜",
        layers=[
            PlannedLayerSpec(
                layerId="layer_wok_base",
                role="vessel",
                visualElements="铁锅",
                restCenter=(320.0, 265.0),
            ),
            PlannedLayerSpec(
                layerId="layer_custom_ginger_dish",
                role="hotspot_target",
                visualElements="葱姜小碟",
                primaryColors=["#E2A326"],
                restCenter=(488.0, 128.0),
            ),
        ],
        hotspot=StepHotspot(
            targetLayerId="layer_custom_ginger_dish",
            label="点击葱姜小碟下锅",
            anchor=HotspotAnchor(x=488.0, y=128.0, radius=44.0),
        ),
        motionBeats=[
            PlannedMotionBeat(
                layerId="layer_custom_ginger_dish",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=0.0),
                    LayerKeyframe(at=1.0, x=-160.0, y=120.0, opacity=0.0),
                ],
            )
        ],
    )

    svg_path, tl_path, timeline, code = generate_fallback_step_artifacts(
        work_dir=tmp_path / "fb",
        step_spec=step,
        visual_spec=visual,
        scene_plan=plan,
    )
    assert svg_path.exists() and tl_path.exists()
    assert timeline.hotspot.target_layer_id == "layer_custom_ginger_dish"
    assert "layer_custom_ginger_dish" in svg_path.read_text(encoding="utf-8")
    assert "drawsvg" in code


@pytest.mark.asyncio
async def test_svgwrite_not_promoted_in_prompt_but_supported_in_sandbox(tmp_path: Path) -> None:
    """Review #1: Prompt guides exclusively toward drawsvg, while svgwrite dependency works."""
    assert "svgwrite" not in STEP_CODER_SYSTEM_PROMPT

    svgwrite_script = """\
import json
import svgwrite

dwg = svgwrite.Drawing("scene.svg", size=("640px", "460px"), viewBox="0 0 640 460")
g = dwg.g(id="layer_pan_item")
g.add(dwg.circle(center=(320, 240), r=36, fill="#E2A326"))
dwg.add(g)
dwg.save()

with open("timeline.json", "w", encoding="utf-8") as f:
    json.dump({
        "stepIndex": 1,
        "canvasWidth": 640,
        "canvasHeight": 460,
        "defaultDurationSec": 2.5,
        "ambientLayers": [],
        "hotspot": {
            "targetLayerId": "layer_pan_item",
            "label": "点击食材翻面",
            "anchor": {"x": 320, "y": 240, "radius": 42},
            "highlightColor": "#E2A326"
        },
        "tracks": [
            {
                "layerId": "layer_pan_item",
                "ease": "easeInOut",
                "keyframes": [
                    {"at": 0.0, "x": 0, "y": 0},
                    {"at": 1.0, "x": 12, "y": -8}
                ]
            }
        ]
    }, f, ensure_ascii=False)
"""
    runner = LocalSubprocessSandboxRunner(base_tmp_dir=tmp_path / "sb_svgw", timeout_sec=10)
    res = await runner.execute_step_script(
        recipe_id="rcp_svgwrite_ok",
        step_index=1,
        attempt=1,
        python_code=svgwrite_script,
    )
    assert res.success is True, f"svgwrite execution failed: {res.stderr}"


@pytest.mark.asyncio
async def test_local_sandbox_enforces_rss_memory_limit_cross_platform(tmp_path: Path) -> None:
    """Review #5: Allocating ~180MB inside sandbox must trip the 64MB RSS cap on macOS & Linux."""
    runner = LocalSubprocessSandboxRunner(
        base_tmp_dir=tmp_path / "sb_mem",
        timeout_sec=10,
        max_memory_mb=64,
    )
    memory_hog_code = """\
chunks = []
for i in range(48):
    chunks.append(bytearray(b"x" * (4 * 1024 * 1024)))
"""
    res = await runner.execute_step_script(
        recipe_id="rcp_mem_hog",
        step_index=1,
        attempt=1,
        python_code=memory_hog_code,
    )
    assert res.success is False
    assert res.error_stage == "memory_limit_exceeded"
