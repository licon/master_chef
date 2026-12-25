"""End-to-end tests for LangGraph Checkpointer, Plan-then-Execute Subgraph, Presets, and SSE API."""

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.agent.checkpointer import CheckpointerManager
from app.agent.graph import build_recipe_graph
from app.agent.llm import LLMConfigurationError, StructuredOutputParseError, invoke_coder_llm
from app.agent.nodes.step_generator import step_coder_node, step_planner_node
from app.agent.runtime import (
    AgentRuntime,
    DuplicateRecipeStreamError,
    bind_current_runtime,
    get_runtime,
    register_runtime,
    reset_current_runtime,
    unregister_runtime,
)
from app.agent.state import StepWorkerState
from app.config import settings
from app.main import create_app, ensure_app_services
from app.sandbox.local_runner import LocalSubprocessSandboxRunner
from app.schemas.events import SSEEnvelope
from app.schemas.recipe import (
    IngredientItem,
    PlannedLayerSpec,
    PlannedMotionBeat,
    RecipeOutline,
    RecipeStepSpec,
    StepScenePlan,
    VisualSpec,
)
from app.schemas.timeline import AmbientLayerLoop, HotspotAnchor, LayerKeyframe, StepHotspot
from app.storage.database import init_database
from app.storage.presets_seed import PRESET_GONGBAO_ID, seed_builtin_presets
from app.storage.repository import RecipeRepository


def _make_step_drawsvg_code(step_index: int, target_layer_id: str, broken: bool = False) -> str:
    """Build real executable drawsvg Python code for sandbox execution in integration tests."""
    svg_group_id = "layer_wrong_id_on_purpose" if broken else target_layer_id
    return f"""\
import json
import drawsvg as draw

d = draw.Drawing(640, 460, origin=(0, 0))
d.append(draw.Rectangle(0, 0, 640, 460, fill="#1B1412"))

g_flame = draw.Group(id="layer_flame")
g_flame.append(draw.Circle(320, 355, 16, fill="#E2A326"))
d.append(g_flame)

g_wok = draw.Group(id="layer_wok")
g_wok.append(draw.Ellipse(320, 268, 150, 106, fill="#2A1D17", stroke="#6E584B", stroke_width=4))
d.append(g_wok)

g_target = draw.Group(id="{svg_group_id}")
g_target.append(draw.Ellipse(490, 130, 42, 24, fill="#FFF8EA", stroke="#C63A1C", stroke_width=3))
d.append(g_target)

d.save_svg("scene.svg")

timeline = {{
    "stepIndex": {step_index},
    "canvasWidth": 640,
    "canvasHeight": 460,
    "defaultDurationSec": 3.2,
    "ambientLayers": [
        {{
            "layerId": "layer_flame",
            "loopType": "pulse",
            "scaleRange": [0.95, 1.05],
            "opacityRange": [0.85, 1.0],
            "periodSec": 0.9
        }}
    ],
    "hotspot": {{
        "targetLayerId": "{target_layer_id}",
        "label": "点击第 {step_index} 步食材碗下锅",
        "anchor": {{"x": 490, "y": 130, "radius": 44}},
        "highlightColor": "#E2A326"
    }},
    "tracks": [
        {{
            "layerId": "{target_layer_id}",
            "ease": "easeInOut",
            "keyframes": [
                {{"at": 0.0, "x": 0, "y": 0, "rotate": 0, "scale": 1.0, "opacity": 1.0}},
                {{"at": 1.0, "x": -165, "y": 125, "rotate": -35, "scale": 0.9, "opacity": 0.0}}
            ]
        }}
    ]
}}

with open("timeline.json", "w", encoding="utf-8") as f:
    json.dump(timeline, f, ensure_ascii=False)
"""


def _parse_sse_frames_like_frontend(raw_stream: str) -> list[SSEEnvelope]:
    """Replicate frontend `sseClient.ts` (`buffer.split('\\n\\n')`) frame parsing verbatim."""
    envelopes: list[SSEEnvelope] = []
    frames = raw_stream.split("\n\n")
    for frame in frames:
        data_line = next(
            (line for line in frame.split("\n") if line.startswith("data:")),
            None,
        )
        if not data_line:
            continue
        raw_json = data_line[5:].strip()
        if not raw_json:
            continue
        envelopes.append(SSEEnvelope.model_validate_json(raw_json))
    return envelopes


def test_schema_emoji_stripping_and_step_scene_plan_validation() -> None:
    outline = RecipeOutline(
        title="番茄炒蛋🍅🔥",
        subtitle="家常零失败 · 滑嫩多汁✨",
        ingredients=[
            IngredientItem(id="", name="土鸡蛋🥚", amount="3 个", group="main"),
            IngredientItem(id="", name="熟透番茄🍅", amount="2 个", group="main"),
        ],
        steps=[
            RecipeStepSpec(
                stepIndex=99,
                actionBadge="打🔥",
                title="蛋液打散🥢",
                summary="加入少许盐打匀",
                interactionIntent="点击蛋碗搅打✨",
            ),
            RecipeStepSpec(
                stepIndex=100,
                actionBadge="炒",
                title="猛火滑蛋",
                summary="热锅凉油滑熟",
                interactionIntent="点击蛋液入锅",
            ),
        ],
    )
    assert outline.title == "番茄炒蛋"
    assert "·" in outline.subtitle
    assert outline.ingredients[0].id == "ing_01"
    assert outline.ingredients[0].name == "土鸡蛋"
    assert [s.step_index for s in outline.steps] == [1, 2]
    assert outline.steps[0].action_badge == "打"

    # StepScenePlan must reject hotspot referencing an undeclared layer
    with pytest.raises(ValidationError, match="not found in layers"):
        StepScenePlan(
            stepIndex=1,
            sceneOverview="测试错配图层",
            layers=[
                PlannedLayerSpec(
                    layerId="layer_wok",
                    role="vessel",
                    visualElements="铁锅",
                ),
                PlannedLayerSpec(
                    layerId="layer_egg_bowl",
                    role="hotspot_target",
                    visualElements="蛋碗",
                ),
            ],
            hotspot=StepHotspot(
                targetLayerId="layer_nonexistent",
                label="点击蛋碗",
                anchor=HotspotAnchor(x=480, y=130, radius=44),
            ),
            motionBeats=[
                PlannedMotionBeat(
                    layerId="layer_egg_bowl",
                    keyframes=[
                        LayerKeyframe(at=0.0, x=0.0, y=0.0),
                        LayerKeyframe(at=1.0, x=-150.0, y=110.0),
                    ],
                )
            ],
        )


@pytest.mark.asyncio
async def test_preset_seeding_and_rest_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    await init_database(sqlite_db)
    await seed_builtin_presets(presets_dir, sqlite_db)

    app = create_app()
    ckpt_mgr = CheckpointerManager(ckpt_db)
    await ckpt_mgr.start()
    app.state.checkpointer_manager = ckpt_mgr
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt_mgr.saver)
    app.state.repository = RecipeRepository(recipes_dir, presets_dir, sqlite_db)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            list_resp = await client.get("/api/v1/recipes")
            assert list_resp.status_code == 200
            items = list_resp.json()
            assert any(item["recipeId"] == PRESET_GONGBAO_ID and item["isPreset"] for item in items)

            manifest_resp = await client.get(f"/api/v1/recipes/{PRESET_GONGBAO_ID}")
            assert manifest_resp.status_code == 200
            manifest = manifest_resp.json()
            assert manifest["outline"]["title"] == "宫保鸡丁"
            assert len(manifest["outline"]["ingredients"]) == 15
            assert len(manifest["outline"]["steps"]) == 7
            assert len(manifest["stepAssets"]) == 7

            svg_resp = await client.get(f"/static/presets/{PRESET_GONGBAO_ID}/step_01.svg")
            assert svg_resp.status_code == 200
            assert 'viewBox="0 0 640 460"' in svg_resp.text

            bad_id_resp = await client.get("/api/v1/recipes/bad..id")
            assert bad_id_resp.status_code == 400
    finally:
        await ckpt_mgr.close()


@pytest.mark.asyncio
async def test_langgraph_plan_then_execute_self_heal_checkpoint_and_resume(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full lifecycle:
    1. Generate 3-step recipe via POST /api/v1/recipes/generate:
       - Step 1 succeeds on attempt 1
       - Step 2 fails attempt 1 (wrong layerId), self-heals on attempt 2
       - Step 3 fails all attempts -> plan-aware fallback (`partial_completed`)
    2. Inspect SQLite checkpoints via GET /api/v1/recipes/{id}/checkpoints.
    3. Resume via POST /api/v1/recipes/{id}/resume:
       - Skips RecipePlanner, AssetDesigner, and Steps 1 & 2
       - Regenerates only fallback Step 3 -> upgrades manifest & SQLite status to `completed`!
    """
    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    await init_database(sqlite_db)
    app = create_app()
    ckpt_mgr = CheckpointerManager(ckpt_db)
    await ckpt_mgr.start()
    repo = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    sandbox = LocalSubprocessSandboxRunner(base_tmp_dir=sandbox_tmp, timeout_sec=10)

    app.state.checkpointer_manager = ckpt_mgr
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt_mgr.saver)
    app.state.repository = repo

    call_counters = {
        "recipe_planner": 0,
        "asset_designer": 0,
        "step_planner": 0,
        "coder_by_step": {1: 0, 2: 0, 3: 0},
    }
    step3_should_succeed = False

    async def fake_structured_invoker(
        schema_cls: type[Any],
        _system_prompt: str,
        user_prompt: str,
    ) -> Any:
        if schema_cls is RecipeOutline:
            call_counters["recipe_planner"] += 1
            return RecipeOutline(
                title="新手番茄炒蛋",
                subtitle="三步滑嫩出锅",
                cuisineTag="家常快手",
                totalTimeLabel="约 8 分钟",
                ingredients=[
                    IngredientItem(id="ing_01", name="鸡蛋", amount="3 个", group="main"),
                    IngredientItem(id="ing_02", name="番茄", amount="2 个", group="main"),
                    IngredientItem(id="ing_03", name="细盐", amount="3g", group="sauce"),
                ],
                steps=[
                    RecipeStepSpec(
                        stepIndex=1,
                        actionBadge="滑",
                        title="热油滑熟鸡蛋",
                        summary="蛋液入热油锅快速推散盛出。",
                        keyPoints=["油热下蛋"],
                        chefTip="八成熟即盛出",
                        heatLevel="high",
                        durationLabel="约 25 秒",
                        interactionIntent="点击蛋液碗倒入锅中滑散",
                    ),
                    RecipeStepSpec(
                        stepIndex=2,
                        actionBadge="煸",
                        title="番茄煸炒出沙",
                        summary="番茄块入锅中火翻炒出红亮汤汁。",
                        keyPoints=["压出茄汁"],
                        chefTip="加少许盐更快出汁",
                        heatLevel="medium",
                        durationLabel="约 1 分钟",
                        interactionIntent="点击番茄碗下锅煸出浓汁",
                    ),
                    RecipeStepSpec(
                        stepIndex=3,
                        actionBadge="合",
                        title="鸡蛋回锅裹汁",
                        summary="倒入滑蛋与茄汁大火翻匀出锅。",
                        keyPoints=["大火快翻"],
                        chefTip="汤汁挂匀即关火",
                        heatLevel="high",
                        durationLabel="约 15 秒",
                        interactionIntent="点击滑蛋碟回锅合炒收汁",
                    ),
                ],
            )

        if schema_cls is VisualSpec:
            call_counters["asset_designer"] += 1
            return VisualSpec(
                canvasViewbox="0 0 640 460",
                primaryVessel="wok",
                vesselCenter=(320.0, 268.0),
                vesselRadius=150.0,
                colorPalette={"egg_gold": "#E2A326", "tomato_red": "#C63A1C"},
            )

        if schema_cls is StepScenePlan:
            call_counters["step_planner"] += 1
            step_idx = 1
            for candidate in (1, 2, 3):
                if f"Step {candidate}" in user_prompt:
                    step_idx = candidate
                    break
            target_id = f"layer_step{step_idx}_bowl"
            return StepScenePlan(
                stepIndex=step_idx,
                sceneOverview=f"第 {step_idx} 步番茄炒蛋子计划",
                layers=[
                    PlannedLayerSpec(
                        layerId="layer_flame",
                        role="ambient",
                        visualElements="灶火",
                        restCenter=(320.0, 355.0),
                    ),
                    PlannedLayerSpec(
                        layerId="layer_wok",
                        role="vessel",
                        visualElements="铁锅",
                        restCenter=(320.0, 268.0),
                    ),
                    PlannedLayerSpec(
                        layerId=target_id,
                        role="hotspot_target",
                        visualElements="投料碗",
                        primaryColors=["#FFF8EA", "#E2A326"],
                        restCenter=(490.0, 130.0),
                    ),
                ],
                hotspot=StepHotspot(
                    targetLayerId=target_id,
                    label=f"点击第 {step_idx} 步料碗入锅",
                    anchor=HotspotAnchor(x=490.0, y=130.0, radius=44.0),
                ),
                ambientLayers=[AmbientLayerLoop(layerId="layer_flame", loopType="pulse")],
                motionBeats=[
                    PlannedMotionBeat(
                        layerId=target_id,
                        keyframes=[
                            LayerKeyframe(at=0.0, x=0.0, y=0.0),
                            LayerKeyframe(at=1.0, x=-165.0, y=125.0, opacity=0.0),
                        ],
                    )
                ],
            )
        raise AssertionError(f"Unexpected schema class: {schema_cls}")

    async def fake_coder_invoker(_system_prompt: str, user_prompt: str) -> str:
        step_idx = 1
        for candidate in (1, 2, 3):
            if f"第 {candidate} 步" in user_prompt:
                step_idx = candidate
                break
        call_counters["coder_by_step"][step_idx] += 1
        attempt_no = call_counters["coder_by_step"][step_idx]
        target_id = f"layer_step{step_idx}_bowl"

        if step_idx == 1:
            return _make_step_drawsvg_code(1, target_id, broken=False)
        if step_idx == 2:
            # Fail on first attempt, then self-heal after receiving sandbox error prompt
            is_broken = attempt_no == 1
            if attempt_no == 2:
                assert "Available layer_* IDs" in user_prompt
            return _make_step_drawsvg_code(2, target_id, broken=is_broken)
        # Step 3 fails during initial run, succeeds during resume run
        return _make_step_drawsvg_code(3, target_id, broken=not step3_should_succeed)

    def test_runtime_factory(
        *,
        recipe_id: str,
        event_queue: asyncio.Queue[SSEEnvelope | None],
        repository: RecipeRepository,
    ) -> AgentRuntime:
        return AgentRuntime(
            recipe_id=recipe_id,
            event_queue=event_queue,
            repository=repository,
            sandbox_runner=sandbox,
            max_concurrency=2,
            max_retries=1,  # 1 initial + 1 retry = 2 max attempts per step
            structured_invoker=fake_structured_invoker,
            coder_invoker=fake_coder_invoker,
        )

    app.state.runtime_factory = test_runtime_factory

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"X-Client-Id": "550e8400-e29b-41d4-a716-446655440001"},
        ) as client:
            # --- Phase 1: Initial SSE Generation ---
            gen_resp = await client.post(
                "/api/v1/recipes/generate",
                json={"prompt": "教我做新手零失败番茄炒蛋"},
            )
            assert gen_resp.status_code == 200
            assert "\r\n\r\n" not in gen_resp.text
            assert "\n\n" in gen_resp.text

            events = _parse_sse_frames_like_frontend(gen_resp.text)
            event_names = [e.event for e in events]

            assert event_names[0] == "session_created"
            assert "recipe_outline_ready" in event_names
            assert "visual_spec_ready" in event_names
            assert "step_code_generated" in event_names
            assert "step_sandbox_error" in event_names
            assert event_names.count("step_asset_ready") == 3
            assert event_names[-1] == "generation_completed"

            # Verify per-step sub-plans were emitted via node_status(step_planner)
            step_plan_events = [
                e
                for e in events
                if e.event == "node_status"
                and e.payload.get("node") == "step_planner"
                and e.payload.get("status") == "completed"
            ]
            assert len(step_plan_events) == 3
            assert "scenePlan" in step_plan_events[0].payload

            recipe_id = events[0].recipe_id
            assert events[-1].payload["status"] == "partial_completed"

            # Check persisted manifest after Phase 1
            m1_resp = await client.get(f"/api/v1/recipes/{recipe_id}")
            assert m1_resp.status_code == 200
            m1 = m1_resp.json()
            assert "ownerId" not in m1
            assert m1["isOwner"] is True
            assert m1["status"] == "partial_completed"
            assert m1["stepAssets"]["1"]["isFallback"] is False
            assert m1["stepAssets"]["1"]["retryCount"] == 0
            assert m1["stepAssets"]["2"]["isFallback"] is False
            assert m1["stepAssets"]["2"]["retryCount"] == 1
            assert m1["stepAssets"]["3"]["isFallback"] is True
            assert m1["metrics"] is not None
            assert m1["metrics"]["totalTokens"] > 0
            assert (
                m1["metrics"]["llmCalls"] >= 9
            )  # 1 planner + 1 designer + 3 step_planners + 5 coder calls
            phase1_tokens = m1["metrics"]["totalTokens"]
            phase1_calls = m1["metrics"]["llmCalls"]

            metrics_events = [e for e in events if e.event == "metrics_updated"]
            assert len(metrics_events) >= 9
            assert events[-1].payload["metrics"]["totalTokens"] == phase1_tokens

            # --- Phase 2: Inspect SQLite Checkpoints ---
            ckpt_resp = await client.get(f"/api/v1/recipes/{recipe_id}/checkpoints")
            assert ckpt_resp.status_code == 200
            ckpts = ckpt_resp.json()
            assert len(ckpts) >= 3
            assert ckpts[0]["hasOutline"] is True
            assert ckpts[0]["hasVisualSpec"] is True

            # --- Phase 3: Breakpoint Resume regenerating ONLY fallback Step 3 ---
            step3_should_succeed = True
            prev_planner_calls = call_counters["recipe_planner"]
            prev_designer_calls = call_counters["asset_designer"]
            prev_step1_coder = call_counters["coder_by_step"][1]
            prev_step2_coder = call_counters["coder_by_step"][2]

            resume_resp = await client.post(
                f"/api/v1/recipes/{recipe_id}/resume",
                json={"retryFallbackSteps": True},
            )
            assert resume_resp.status_code == 200
            resume_events = _parse_sse_frames_like_frontend(resume_resp.text)
            assert resume_events[0].event == "session_created"
            assert resume_events[0].payload["resumed"] is True
            assert resume_events[-1].event == "generation_completed"
            assert resume_events[-1].payload["status"] == "completed"

            # RecipePlanner, AssetDesigner, Step 1 Coder, and Step 2 Coder were NOT called again!
            assert call_counters["recipe_planner"] == prev_planner_calls
            assert call_counters["asset_designer"] == prev_designer_calls
            assert call_counters["coder_by_step"][1] == prev_step1_coder
            assert call_counters["coder_by_step"][2] == prev_step2_coder
            assert call_counters["coder_by_step"][3] == 3  # 2 initial failed attempts + 1 resumed

            m2_resp = await client.get(f"/api/v1/recipes/{recipe_id}")
            m2 = m2_resp.json()
            assert m2["status"] == "completed"
            assert m2["stepAssets"]["3"]["isFallback"] is False
            assert m2["metrics"]["totalTokens"] > phase1_tokens
            assert m2["metrics"]["llmCalls"] > phase1_calls
            assert (
                resume_events[-1].payload["metrics"]["totalTokens"] == m2["metrics"]["totalTokens"]
            )
    finally:
        await ckpt_mgr.close()


@pytest.mark.asyncio
async def test_unconfigured_api_key_streams_generation_failed_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)
    monkeypatch.setattr(settings, "llm_api_key", "")

    await init_database(sqlite_db)
    app = create_app()
    ckpt_mgr = CheckpointerManager(ckpt_db)
    await ckpt_mgr.start()
    app.state.checkpointer_manager = ckpt_mgr
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt_mgr.saver)
    app.state.repository = RecipeRepository(recipes_dir, presets_dir, sqlite_db)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"X-Client-Id": "550e8400-e29b-41d4-a716-446655440002"},
        ) as client:
            resp = await client.post(
                "/api/v1/recipes/generate",
                json={"prompt": "做一道红烧肉"},
            )
            assert resp.status_code == 200
            events = _parse_sse_frames_like_frontend(resp.text)
            assert events[0].event == "session_created"
            assert events[-1].event == "generation_failed"
            assert events[-1].payload["errorType"] == "LLMConfigurationError"
    finally:
        await ckpt_mgr.close()


@pytest.mark.asyncio
async def test_mid_flight_crash_resumes_from_sqlite_checkpoint_across_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Simulate a hard crash inside AssetDesigner after RecipePlanner checkpointed,
    close and reopen SQLite CheckpointerManager (simulating process restart),
    and verify POST /resume continues directly from pending `asset_designer` checkpoint!
    """
    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    await init_database(sqlite_db)
    sandbox = LocalSubprocessSandboxRunner(base_tmp_dir=sandbox_tmp, timeout_sec=10)
    planner_calls = 0
    crash_asset_designer = True

    async def crashable_structured_invoker(
        schema_cls: type[Any],
        _system_prompt: str,
        _user_prompt: str,
    ) -> Any:
        nonlocal planner_calls
        if schema_cls is RecipeOutline:
            planner_calls += 1
            return RecipeOutline(
                title="清炒时蔬",
                ingredients=[
                    IngredientItem(id="ing_01", name="上海青", amount="250g", group="main"),
                    IngredientItem(id="ing_02", name="蒜末", amount="8g", group="side"),
                ],
                steps=[
                    RecipeStepSpec(
                        stepIndex=1,
                        actionBadge="爆",
                        title="蒜末爆香",
                        summary="热油下蒜末爆出香味。",
                        interactionIntent="点击蒜末碟下锅",
                    ),
                    RecipeStepSpec(
                        stepIndex=2,
                        actionBadge="炒",
                        title="猛火快炒青菜",
                        summary="倒入青菜大火断生。",
                        interactionIntent="点击青菜入锅快炒",
                    ),
                ],
            )
        if schema_cls is VisualSpec:
            if crash_asset_designer:
                raise RuntimeError("Simulated upstream network outage during AssetDesigner")
            return VisualSpec(
                primaryVessel="wok",
                vesselCenter=(320.0, 268.0),
                vesselRadius=150.0,
                colorPalette={"greens": "#3F7A31"},
            )
        if schema_cls is StepScenePlan:
            return StepScenePlan(
                stepIndex=1,
                sceneOverview="快炒分镜",
                layers=[
                    PlannedLayerSpec(
                        layerId="layer_flame",
                        role="ambient",
                        visualElements="火苗",
                    ),
                    PlannedLayerSpec(
                        layerId="layer_wok",
                        role="vessel",
                        visualElements="铁锅",
                    ),
                    PlannedLayerSpec(
                        layerId="layer_veggie_bowl",
                        role="hotspot_target",
                        visualElements="菜碗",
                        restCenter=(490.0, 130.0),
                    ),
                ],
                hotspot=StepHotspot(
                    targetLayerId="layer_veggie_bowl",
                    label="点击投料下锅",
                    anchor=HotspotAnchor(x=490.0, y=130.0, radius=44.0),
                ),
                ambientLayers=[AmbientLayerLoop(layerId="layer_flame")],
                motionBeats=[
                    PlannedMotionBeat(
                        layerId="layer_veggie_bowl",
                        keyframes=[
                            LayerKeyframe(at=0.0, x=0.0, y=0.0),
                            LayerKeyframe(at=1.0, x=-160.0, y=120.0, opacity=0.0),
                        ],
                    )
                ],
            )
        raise AssertionError(f"Unexpected schema: {schema_cls}")

    async def simple_coder_invoker(_sys: str, user_prompt: str) -> str:
        step_idx = 2 if "第 2 步" in user_prompt else 1
        return _make_step_drawsvg_code(step_idx, "layer_veggie_bowl", broken=False)

    def make_factory() -> Any:
        def _factory(
            *,
            recipe_id: str,
            event_queue: asyncio.Queue[SSEEnvelope | None],
            repository: RecipeRepository,
        ) -> AgentRuntime:
            return AgentRuntime(
                recipe_id=recipe_id,
                event_queue=event_queue,
                repository=repository,
                sandbox_runner=sandbox,
                max_retries=1,
                structured_invoker=crashable_structured_invoker,
                coder_invoker=simple_coder_invoker,
            )

        return _factory

    # --- Process Instance 1: Crashes mid-graph at AssetDesigner ---
    app1 = create_app()
    ckpt1 = CheckpointerManager(ckpt_db)
    await ckpt1.start()
    app1.state.checkpointer_manager = ckpt1
    app1.state.recipe_graph = build_recipe_graph(checkpointer=ckpt1.saver)
    app1.state.repository = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    app1.state.runtime_factory = make_factory()

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app1),
            base_url="http://test",
            headers={"X-Client-Id": "550e8400-e29b-41d4-a716-446655440003"},
        ) as client1:
            r1 = await client1.post("/api/v1/recipes/generate", json={"prompt": "清炒上海青"})
            ev1 = _parse_sse_frames_like_frontend(r1.text)
            assert ev1[-1].event == "generation_failed"
            assert "Simulated upstream network outage" in ev1[-1].payload["error"]
            crashed_recipe_id = ev1[0].recipe_id
            assert planner_calls == 1
    finally:
        await ckpt1.close()

    # --- Process Instance 2: Reconnects to SQLite checkpoints.db and resumes ---
    crash_asset_designer = False
    app2 = create_app()
    ckpt2 = CheckpointerManager(ckpt_db)
    await ckpt2.start()
    app2.state.checkpointer_manager = ckpt2
    app2.state.recipe_graph = build_recipe_graph(checkpointer=ckpt2.saver)
    app2.state.repository = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    app2.state.runtime_factory = make_factory()

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app2),
            base_url="http://test",
            headers={"X-Client-Id": "550e8400-e29b-41d4-a716-446655440003"},
        ) as client2:
            ckpts_before = (
                await client2.get(f"/api/v1/recipes/{crashed_recipe_id}/checkpoints")
            ).json()
            assert ckpts_before[0]["nextNodes"] == ["asset_designer"]

            r2 = await client2.post(f"/api/v1/recipes/{crashed_recipe_id}/resume")
            assert r2.status_code == 200
            ev2 = _parse_sse_frames_like_frontend(r2.text)
            assert ev2[0].payload["pendingCheckpointNodes"] == ["asset_designer"]
            assert ev2[-1].event == "generation_completed"
            assert ev2[-1].payload["status"] == "completed"
            assert ev2[-1].payload["readySteps"] == 2
            # RecipePlanner was NOT called again because LangGraph resumed at asset_designer!
            assert planner_calls == 1
    finally:
        await ckpt2.close()


@pytest.mark.asyncio
async def test_step_planner_surfaces_recoverable_degradation_and_propagates_fatal_errors(
    tmp_path: Path,
) -> None:
    """Review #2: Recoverable parse error logs warning & sets isFallbackPlan=True,
    while fatal errors (e.g. LLMConfigurationError / RuntimeError) are NOT swallowed.
    """
    repo = RecipeRepository(
        tmp_path / "recipes",
        tmp_path / "presets",
        tmp_path / "chef.db",
    )
    queue: asyncio.Queue[SSEEnvelope | None] = asyncio.Queue()

    step_in_place = RecipeStepSpec(
        stepIndex=2,
        actionBadge="焖",
        title="盖盖焖煮入味",
        summary="小火盖盖焖煮收浓汤汁。",
        interactionIntent="点击锅具盖盖焖煮翻炒",
    )
    visual = VisualSpec(vesselCenter=(318.0, 266.0), vesselRadius=150.0)

    async def recoverable_fail_invoker(_cls: Any, _sys: str, _usr: str) -> Any:
        raise StructuredOutputParseError("Malformed JSON from model after repair")

    rt_recoverable = AgentRuntime(
        recipe_id="rcp_plan_warn",
        event_queue=queue,
        repository=repo,
        structured_invoker=recoverable_fail_invoker,
    )
    tok = bind_current_runtime(rt_recoverable)
    try:
        out = await step_planner_node(
            StepWorkerState(
                worker_recipe_id="rcp_plan_warn",
                worker_recipe_title="红烧肉",
                worker_step_spec=step_in_place,
                worker_visual_spec=visual,
            )
        )
        assert "errors" in out and "degraded to default template" in out["errors"][0]
        # In-place interaction intent places hotspot on the vessel ingredients instead of side bowl
        assert out["scene_plan"].hotspot.target_layer_id == "layer_wok_ingredients"

        emitted: list[SSEEnvelope] = []
        while not queue.empty():
            item = await queue.get()
            if item is not None:
                emitted.append(item)
        completed_evt = [e for e in emitted if e.payload.get("status") == "completed"][0]
        assert completed_evt.payload["isFallbackPlan"] is True
        assert "StructuredOutputParseError" in completed_evt.payload["warning"]
    finally:
        reset_current_runtime(tok)

    async def fatal_auth_invoker(_cls: Any, _sys: str, _usr: str) -> Any:
        raise LLMConfigurationError("Invalid API key")

    rt_fatal = AgentRuntime(
        recipe_id="rcp_plan_fatal",
        repository=repo,
        structured_invoker=fatal_auth_invoker,
    )
    tok2 = bind_current_runtime(rt_fatal)
    try:
        with pytest.raises(LLMConfigurationError, match="Invalid API key"):
            await step_planner_node(
                StepWorkerState(
                    worker_recipe_id="rcp_plan_fatal",
                    worker_recipe_title="红烧肉",
                    worker_step_spec=step_in_place,
                    worker_visual_spec=visual,
                )
            )
    finally:
        reset_current_runtime(tok2)


@pytest.mark.asyncio
async def test_ensure_app_services_double_checked_lock_prevents_duplicate_connections(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review #3: Concurrent first requests must initialize CheckpointerManager strictly once."""
    monkeypatch.setattr(settings, "recipes_dir", tmp_path / "r")
    monkeypatch.setattr(settings, "presets_dir", tmp_path / "p")
    monkeypatch.setattr(settings, "sandbox_tmp_dir", tmp_path / "s")
    monkeypatch.setattr(settings, "sqlite_db_path", tmp_path / "m.db")
    monkeypatch.setattr(settings, "checkpoint_db_path", tmp_path / "c.db")

    start_calls = 0
    orig_start = CheckpointerManager.start

    async def counted_start(self: CheckpointerManager) -> Any:
        nonlocal start_calls
        await asyncio.sleep(0.03)
        start_calls += 1
        return await orig_start(self)

    monkeypatch.setattr(CheckpointerManager, "start", counted_start)
    fresh_app = create_app()
    try:
        results = await asyncio.gather(*(ensure_app_services(fresh_app) for _ in range(8)))
        assert start_calls == 1
        first_graph = results[0][0]
        assert all(g is first_graph for g, _ in results)
    finally:
        ckpt: CheckpointerManager | None = getattr(fresh_app.state, "checkpointer_manager", None)
        if ckpt is not None:
            await ckpt.close()


@pytest.mark.asyncio
async def test_runtime_registry_blocks_concurrent_same_recipe_stream_and_returns_409(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review #4: Concurrent stream on active recipe_id raises 409 and preserves active queue."""
    recipes_dir = tmp_path / "r"
    presets_dir = tmp_path / "p"
    sqlite_db = tmp_path / "m.db"
    ckpt_db = tmp_path / "c.db"
    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", tmp_path / "s")
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    rt1 = AgentRuntime(recipe_id="rcp_active_lock")
    rt2 = AgentRuntime(recipe_id="rcp_active_lock")
    register_runtime(rt1)
    try:
        with pytest.raises(DuplicateRecipeStreamError):
            register_runtime(rt2)
        # Unregistering with wrong runtime instance must NOT detach rt1
        unregister_runtime("rcp_active_lock", rt2)
        assert get_runtime("rcp_active_lock") is rt1
    finally:
        unregister_runtime("rcp_active_lock", rt1)

    # Verify HTTP 409 on POST /api/v1/recipes/{id}/resume when recipe is already streaming
    await init_database(sqlite_db)
    repo = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    from datetime import UTC, datetime

    from app.schemas.recipe import RecipeManifest

    sample_manifest = RecipeManifest(
        recipeId="rcp_busy_01",
        ownerId="550e8400-e29b-41d4-a716-446655440004",
        sourcePrompt="测试并发恢复互斥",
        status="generating",
        isPreset=False,
        createdAt=datetime.now(UTC),
        outline=RecipeOutline(
            title="清蒸鲈鱼",
            ingredients=[IngredientItem(id="ing_01", name="鲈鱼", amount="1 条", group="main")],
            steps=[
                RecipeStepSpec(
                    stepIndex=1,
                    actionBadge="改",
                    title="鱼身改刀",
                    summary="打花刀抹盐。",
                    interactionIntent="点击姜葱铺鱼身",
                ),
                RecipeStepSpec(
                    stepIndex=2,
                    actionBadge="蒸",
                    title="大火清蒸",
                    summary="沸水上锅蒸八分钟。",
                    interactionIntent="点击蒸锅盖盖清蒸",
                ),
            ],
        ),
    )
    await repo.save_manifest(sample_manifest)

    app = create_app()
    ckpt = CheckpointerManager(ckpt_db)
    await ckpt.start()
    app.state.checkpointer_manager = ckpt
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt.saver)
    app.state.repository = repo

    active_rt = AgentRuntime(recipe_id="rcp_busy_01", repository=repo)
    register_runtime(active_rt)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"X-Client-Id": "550e8400-e29b-41d4-a716-446655440004"},
        ) as client:
            conflict_resp = await client.post("/api/v1/recipes/rcp_busy_01/resume")
            assert conflict_resp.status_code == 409
    finally:
        unregister_runtime("rcp_busy_01", active_rt)
        await ckpt.close()


@pytest.mark.asyncio
async def test_streaming_coder_and_llm_error_retry_prompt_and_file_logging(
    tmp_path: Path,
) -> None:
    """Verify:
    1. `invoke_coder_llm` streams via `astream` (tolerating empty reasoning chunks).
    2. `step_coder_node` reuses initial prompt (not repair prompt) after `llm_error`.
    3. `configure_app_logging` writes detailed diagnostics into the rotating log file.
    """
    from collections.abc import AsyncIterator
    from types import SimpleNamespace

    from app.logging_config import configure_app_logging

    log_file = configure_app_logging(tmp_path / "logs" / "backend.log")

    class FakeStreamingCoderLLM:
        model_name = "fake-streaming-coder"

        async def astream(self, _messages: Any) -> AsyncIterator[Any]:
            # Simulate reasoning chunks (empty content) followed by streamed code chunks
            yield SimpleNamespace(content="")
            yield SimpleNamespace(content="```python\nimport drawsvg as draw\n")
            yield SimpleNamespace(content="d = draw.Drawing(640, 460)\n```")

    extracted = await invoke_coder_llm(FakeStreamingCoderLLM(), "sys", "usr")
    assert "import drawsvg as draw" in extracted
    assert "```" not in extracted

    captured_prompts: list[str] = []

    async def flaky_coder_invoker(_sys: str, user_prompt: str) -> str:
        captured_prompts.append(user_prompt)
        if len(captured_prompts) == 1:
            raise TimeoutError("Request timed out.")
        return "import drawsvg as draw\nd = draw.Drawing(640, 460)"

    step_spec = RecipeStepSpec(
        stepIndex=1,
        actionBadge="炒",
        title="热锅滑蛋",
        summary="热锅温油滑炒蛋液。",
        interactionIntent="点击蛋碗倒入锅中",
    )
    visual_spec = VisualSpec(vesselCenter=(320.0, 268.0), vesselRadius=150.0)

    rt = AgentRuntime(
        recipe_id="rcp_stream_retry",
        repository=RecipeRepository(
            tmp_path / "recipes",
            tmp_path / "presets",
            tmp_path / "chef.db",
        ),
        coder_invoker=flaky_coder_invoker,
    )
    tok = bind_current_runtime(rt)
    try:
        state_attempt_1 = await step_coder_node(
            StepWorkerState(
                worker_recipe_id="rcp_stream_retry",
                worker_recipe_title="番茄炒蛋",
                worker_step_spec=step_spec,
                worker_visual_spec=visual_spec,
                attempt=0,
                max_attempts=3,
            )
        )
        assert state_attempt_1["attempt"] == 1
        assert state_attempt_1["last_error_stage"] == "llm_error"
        assert state_attempt_1["current_code"] == ""

        # Attempt 2 after llm_error (empty current_code) must use initial prompt, NOT repair prompt
        state_attempt_2 = await step_coder_node(
            StepWorkerState(
                worker_recipe_id="rcp_stream_retry",
                worker_recipe_title="番茄炒蛋",
                worker_step_spec=step_spec,
                worker_visual_spec=visual_spec,
                attempt=1,
                max_attempts=3,
                current_code=state_attempt_1["current_code"],
                last_error_stage=state_attempt_1["last_error_stage"],
                last_error=state_attempt_1["last_error"],
            )
        )
        assert state_attempt_2["attempt"] == 2
        assert "import drawsvg as draw" in state_attempt_2["current_code"]
        assert len(captured_prompts) == 2
        assert "上一版失败的 Python 脚本" not in captured_prompts[1]
    finally:
        reset_current_runtime(tok)

    log_contents = log_file.read_text(encoding="utf-8")
    assert "LLM stream completed [coder_drawsvg" in log_contents
    assert "step_coder attempt 1/3 failed" in log_contents
    assert "TimeoutError" in log_contents


@pytest.mark.asyncio
async def test_llm_exact_stream_usage_and_structured_include_raw_metrics(
    tmp_path: Path,
) -> None:
    """Verify exact token extraction from `usage_metadata` in both `with_structured_output`
    (`include_raw=True`) and `astream`, streaming real-time `metrics_updated` SSE events.
    """
    from collections.abc import AsyncIterator
    from types import SimpleNamespace

    from app.agent.llm import invoke_structured_llm

    class FakeStructuredLLM:
        model_name = "fake-planner-gpt"

        def with_structured_output(self, schema_cls: Any, *, include_raw: bool = False) -> Any:
            assert include_raw is True

            class _Runner:
                async def ainvoke(self, _messages: Any) -> dict[str, Any]:
                    parsed_obj = schema_cls(
                        primaryVessel="wok",
                        vesselCenter=(320.0, 265.0),
                        vesselRadius=150.0,
                        colorPalette={"chili": "#C63A1C"},
                    )
                    raw_msg = SimpleNamespace(
                        content="{}",
                        usage_metadata={
                            "input_tokens": 420,
                            "output_tokens": 180,
                            "total_tokens": 600,
                        },
                    )
                    return {"raw": raw_msg, "parsed": parsed_obj, "parsing_error": None}

            return _Runner()

    class FakeCoderWithUsageLLM:
        model_name = "fake-coder-gpt"

        async def astream(self, _messages: Any) -> AsyncIterator[Any]:
            yield SimpleNamespace(content="```python\nx = 1\n```", usage_metadata=None)
            yield SimpleNamespace(
                content="",
                usage_metadata={
                    "input_tokens": 900,
                    "output_tokens": 350,
                    "total_tokens": 1250,
                },
            )

    queue: asyncio.Queue[SSEEnvelope | None] = asyncio.Queue()
    rt = AgentRuntime(
        recipe_id="rcp_exact_tokens",
        event_queue=queue,
        repository=RecipeRepository(
            tmp_path / "recipes",
            tmp_path / "presets",
            tmp_path / "chef.db",
        ),
    )
    tok = bind_current_runtime(rt)
    try:
        spec = await invoke_structured_llm(FakeStructuredLLM(), VisualSpec, "sys", "usr")
        assert spec.primary_vessel == "wok"

        code = await invoke_coder_llm(FakeCoderWithUsageLLM(), "sys", "usr")
        assert code == "x = 1"

        snap = rt.snapshot_metrics()
        assert snap.input_tokens == 1320
        assert snap.output_tokens == 530
        assert snap.total_tokens == 1850
        assert snap.llm_calls == 2
        assert snap.is_estimated is False

        emitted: list[SSEEnvelope] = []
        while not queue.empty():
            evt = await queue.get()
            if evt is not None:
                emitted.append(evt)
        assert [e.event for e in emitted] == ["metrics_updated", "metrics_updated"]
        assert emitted[0].payload["metrics"]["totalTokens"] == 600
        assert emitted[1].payload["metrics"]["totalTokens"] == 1850
    finally:
        reset_current_runtime(tok)


@pytest.mark.asyncio
async def test_malformed_usage_metadata_never_aborts_stream_and_live_metrics_flush_to_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression coverage for Code Review #1 & #2:
    1. Non-numeric / malformed `usage_metadata` or `response_metadata` fields (strings like 'N/A',
       nested dicts, booleans, NaN) must NEVER crash `invoke_coder_llm` or `invoke_structured_llm`.
    2. `record_llm_usage` immediately flushes updated token counts to `manifest.json`, AND
       `GET /api/v1/recipes/{id}` overlays live `active_runtime.snapshot_metrics()` while running.
    """
    from collections.abc import AsyncIterator
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from app.schemas.recipe import RecipeManifest

    recipes_dir = tmp_path / "recipes"
    presets_dir = tmp_path / "presets"
    sqlite_db = tmp_path / "chef.db"
    ckpt_db = tmp_path / "ckpt.db"
    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    await init_database(sqlite_db)
    repo = RecipeRepository(recipes_dir, presets_dir, sqlite_db)

    recipe_id = "rcp_review_regression"
    await repo.save_manifest(
        RecipeManifest(
            recipeId=recipe_id,
            sourcePrompt="麻婆豆腐",
            status="generating",
            isPreset=False,
            createdAt=datetime.now(UTC),
            outline=RecipeOutline(
                title="麻婆豆腐",
                ingredients=[IngredientItem(id="i1", name="嫩豆腐", amount="400g", group="main")],
                steps=[
                    RecipeStepSpec(
                        stepIndex=1,
                        actionBadge="焯",
                        title="盐水焯豆腐",
                        summary="去除豆腥味。",
                        interactionIntent="点击豆腐入锅",
                    ),
                    RecipeStepSpec(
                        stepIndex=2,
                        actionBadge="烧",
                        title="豆瓣烧入味",
                        summary="小火咕嘟收汁。",
                        interactionIntent="点击花椒面撒入",
                    ),
                ],
            ),
        )
    )

    class MalformedUsageCoderLLM:
        model_name = "gateway-with-quirky-usage"

        async def astream(self, _messages: Any) -> AsyncIterator[Any]:
            yield SimpleNamespace(
                content="```python\nimport drawsvg as draw\n```",
                usage_metadata={
                    "input_tokens": "N/A",
                    "output_tokens": {"text": 99},
                    "total_tokens": float("nan"),
                },
                response_metadata={"token_usage": {"prompt_tokens": True, "total_tokens": "bad"}},
            )

    class StringNumberUsageCoderLLM:
        model_name = "gateway-with-string-ints"

        async def astream(self, _messages: Any) -> AsyncIterator[Any]:
            yield SimpleNamespace(
                content="```python\nd = 1\n```",
                usage_metadata=None,
                response_metadata={
                    "token_usage": {
                        "prompt_tokens": "310",
                        "completion_tokens": "90.0",
                        "total_tokens": "400",
                    }
                },
            )

    rt = AgentRuntime(recipe_id=recipe_id, repository=repo)
    register_runtime(rt)
    tok = bind_current_runtime(rt)
    try:
        # 1. Malformed usage fields must NOT raise; falls back cleanly to offline estimate
        code1 = await invoke_coder_llm(MalformedUsageCoderLLM(), "sys prompt", "user prompt")
        assert "import drawsvg as draw" in code1
        snap1 = rt.snapshot_metrics()
        assert snap1.llm_calls == 1
        assert snap1.total_tokens > 0
        assert snap1.is_estimated is True

        # 2. Numeric string fields ("310", "90.0") coerce cleanly without failing
        code2 = await invoke_coder_llm(StringNumberUsageCoderLLM(), "sys", "usr")
        assert code2 == "d = 1"
        snap2 = rt.snapshot_metrics()
        assert snap2.llm_calls == 2
        assert snap2.total_tokens == snap1.total_tokens + 400

        # 3. Disk manifest.json must ALREADY reflect snap2 before any node persister/finalizer runs!
        disk_manifest = await repo.load_manifest(recipe_id)
        assert disk_manifest is not None and disk_manifest.metrics is not None
        assert disk_manifest.metrics.llm_calls == 2
        assert disk_manifest.metrics.total_tokens == snap2.total_tokens

        # 4. GET /api/v1/recipes/{id} overlays live elapsedMs from active runtime
        await asyncio.sleep(0.02)
        app = create_app()
        ckpt = CheckpointerManager(ckpt_db)
        await ckpt.start()
        app.state.checkpointer_manager = ckpt
        app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt.saver)
        app.state.repository = repo
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/v1/recipes/{recipe_id}")
                assert resp.status_code == 200
                live_data = resp.json()
                assert live_data["metrics"]["totalTokens"] == snap2.total_tokens
                assert live_data["metrics"]["elapsedMs"] >= disk_manifest.metrics.elapsed_ms
        finally:
            await ckpt.close()
    finally:
        reset_current_runtime(tok)
        unregister_runtime(recipe_id, rt)


@pytest.mark.asyncio
async def test_browser_uuid_isolation_legacy_migration_readonly_share_and_resume_auth(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify multi-browser UUID isolation:
    1. Legacy SQLite DB without `owner_id` migrates cleanly; unowned non-presets stay hidden.
    2. Browser A and Browser B each only see preset Gongbao Chicken + their own tasks.
    3. Direct link `GET /recipes/{id}` allows read-only sharing while stripping `ownerId`.
    4. `POST /recipes/{id}/resume` and `GET /recipes/{id}/checkpoints` reject non-owners with 403
       and missing/malformed `X-Client-Id` headers with 400.
    """
    from datetime import UTC, datetime

    import aiosqlite

    from app.schemas.recipe import RecipeManifest

    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)

    # 1. Simulate pre-upgrade SQLite database WITHOUT `owner_id` column
    sqlite_db.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(sqlite_db) as db:
        await db.execute(
            """
            CREATE TABLE recipes (
                recipe_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                subtitle TEXT NOT NULL DEFAULT '',
                source_prompt TEXT NOT NULL,
                step_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                is_preset INTEGER NOT NULL DEFAULT 0,
                manifest_path TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        await db.commit()

    def _make_manifest(
        recipe_id: str,
        title: str,
        owner_id: str | None,
        created_hour: int,
    ) -> RecipeManifest:
        return RecipeManifest(
            recipeId=recipe_id,
            ownerId=owner_id,
            sourcePrompt=f"制作{title}",
            status="partial_completed",
            isPreset=False,
            createdAt=datetime(2026, 12, 24, created_hour, 0, 0, tzinfo=UTC),
            outline=RecipeOutline(
                title=title,
                ingredients=[IngredientItem(id="ing_01", name="主料", amount="200g", group="main")],
                steps=[
                    RecipeStepSpec(
                        stepIndex=1,
                        actionBadge="切",
                        title="改刀备料",
                        summary="切块备用。",
                        interactionIntent="点击食材入碗",
                    ),
                    RecipeStepSpec(
                        stepIndex=2,
                        actionBadge="炒",
                        title="大火快炒",
                        summary="猛火翻匀出锅。",
                        interactionIntent="点击料碗下锅",
                    ),
                ],
            ),
        )

    # Write a legacy unowned manifest directly to disk before migration & sync
    legacy_id = "rcp_20261220_legacy01"
    legacy_dir = recipes_dir / legacy_id
    legacy_dir.mkdir(parents=True, exist_ok=True)
    legacy_manifest = _make_manifest(legacy_id, "旧版无归属回锅肉", owner_id=None, created_hour=1)
    (legacy_dir / "manifest.json").write_text(
        legacy_manifest.model_dump_json(by_alias=True, indent=2),
        encoding="utf-8",
    )

    # Run startup migration, preset seeding, and disk-to-SQLite sync
    await init_database(sqlite_db)
    await seed_builtin_presets(presets_dir, sqlite_db)
    repo = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    await repo.sync_disk_to_sqlite()

    client_a = "11111111-aaaa-4111-8111-111111111111"
    client_b = "22222222-bbbb-4222-8222-222222222222"
    rcp_a_id = "rcp_20261224_browsera"
    rcp_b_id = "rcp_20261224_browserb"

    await repo.save_manifest(_make_manifest(rcp_a_id, "浏览器A鱼香肉丝", client_a, created_hour=2))
    await repo.save_manifest(_make_manifest(rcp_b_id, "浏览器B水煮牛肉", client_b, created_hour=3))

    app = create_app()
    ckpt_mgr = CheckpointerManager(ckpt_db)
    await ckpt_mgr.start()
    app.state.checkpointer_manager = ckpt_mgr
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt_mgr.saver)
    app.state.repository = repo

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Anonymous list -> ONLY preset Gongbao Chicken (no legacy, no A, no B)
            anon_list = (await client.get("/api/v1/recipes")).json()
            assert [item["recipeId"] for item in anon_list] == [PRESET_GONGBAO_ID]

            # Browser A list -> preset Gongbao Chicken + Browser A's recipe ONLY
            a_list = (await client.get("/api/v1/recipes", headers={"X-Client-Id": client_a})).json()
            assert [item["recipeId"] for item in a_list] == [PRESET_GONGBAO_ID, rcp_a_id]

            # Browser B list -> preset Gongbao Chicken + Browser B's recipe ONLY
            b_list = (await client.get("/api/v1/recipes", headers={"X-Client-Id": client_b})).json()
            assert [item["recipeId"] for item in b_list] == [PRESET_GONGBAO_ID, rcp_b_id]

            # Malformed X-Client-Id header -> 400 Bad Request
            bad_hdr = await client.get("/api/v1/recipes", headers={"X-Client-Id": "short"})
            assert bad_hdr.status_code == 400

            # Direct link sharing: Browser B can read Browser A's recipe, but ownerId is stripped
            shared_resp = await client.get(
                f"/api/v1/recipes/{rcp_a_id}",
                headers={"X-Client-Id": client_b},
            )
            assert shared_resp.status_code == 200
            shared_body = shared_resp.json()
            assert shared_body["recipeId"] == rcp_a_id
            assert "ownerId" not in shared_body
            assert "owner_id" not in shared_body
            assert shared_body["isOwner"] is False
            assert client_a not in shared_resp.text

            # Owner reading own recipe gets isOwner == True (still without exposing raw ownerId)
            owner_resp = await client.get(
                f"/api/v1/recipes/{rcp_a_id}",
                headers={"X-Client-Id": client_a},
            )
            assert owner_resp.status_code == 200
            owner_body = owner_resp.json()
            assert "ownerId" not in owner_body
            assert owner_body["isOwner"] is True

            # Preset recipe has isOwner == False for everyone
            preset_body = (
                await client.get(
                    f"/api/v1/recipes/{PRESET_GONGBAO_ID}",
                    headers={"X-Client-Id": client_a},
                )
            ).json()
            assert preset_body["isPreset"] is True
            assert preset_body["isOwner"] is False

            # Missing X-Client-Id on /generate and /resume -> 400
            no_hdr_gen = await client.post("/api/v1/recipes/generate", json={"prompt": "蛋炒饭"})
            assert no_hdr_gen.status_code == 400
            no_hdr_resume = await client.post(f"/api/v1/recipes/{rcp_a_id}/resume")
            assert no_hdr_resume.status_code == 400

            # Browser B cannot resume or inspect checkpoints of Browser A's recipe -> 403
            b_resume_a = await client.post(
                f"/api/v1/recipes/{rcp_a_id}/resume",
                headers={"X-Client-Id": client_b},
            )
            assert b_resume_a.status_code == 403

            b_ckpt_a = await client.get(
                f"/api/v1/recipes/{rcp_a_id}/checkpoints",
                headers={"X-Client-Id": client_b},
            )
            assert b_ckpt_a.status_code == 403

            # Legacy unowned recipe cannot be hijacked/resumed by Browser A -> 403
            a_resume_legacy = await client.post(
                f"/api/v1/recipes/{legacy_id}/resume",
                headers={"X-Client-Id": client_a},
            )
            assert a_resume_legacy.status_code == 403
    finally:
        await ckpt_mgr.close()


def test_rate_limit_settings_parsing_defaults_and_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify rate limit env vars default to None and normalize empty/0/positive values."""
    from app.config import Settings

    monkeypatch.delenv("RATE_LIMIT_DAILY_PER_UUID", raising=False)
    monkeypatch.delenv("RATE_LIMIT_DAILY_TOTAL", raising=False)
    monkeypatch.delenv("RATE_LIMIT_TIMEZONE", raising=False)

    default_cfg = Settings(_env_file=None)
    assert default_cfg.rate_limit_daily_per_uuid is None
    assert default_cfg.rate_limit_daily_total is None
    assert default_cfg.rate_limit_timezone == "Asia/Shanghai"

    empty_cfg = Settings(
        _env_file=None,
        rate_limit_daily_per_uuid="",
        rate_limit_daily_total="  ",
        rate_limit_timezone=" ",
    )
    assert empty_cfg.rate_limit_daily_per_uuid is None
    assert empty_cfg.rate_limit_daily_total is None
    assert empty_cfg.rate_limit_timezone == "Asia/Shanghai"

    zero_cfg = Settings(
        _env_file=None,
        rate_limit_daily_per_uuid="0",
        rate_limit_daily_total=0,
    )
    assert zero_cfg.rate_limit_daily_per_uuid is None
    assert zero_cfg.rate_limit_daily_total is None

    active_cfg = Settings(
        _env_file=None,
        rate_limit_daily_per_uuid="3",
        rate_limit_daily_total="10",
        rate_limit_timezone="UTC",
    )
    assert active_cfg.rate_limit_daily_per_uuid == 3
    assert active_cfg.rate_limit_daily_total == 10
    assert active_cfg.rate_limit_timezone == "UTC"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, rate_limit_daily_per_uuid=-1)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, rate_limit_daily_total="not_a_number")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, rate_limit_timezone="Mars/Olympus_Mons")


@pytest.mark.asyncio
async def test_daily_rate_limits_per_uuid_and_global_with_resume_exemption_and_day_rollover(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify:
    1. Per-UUID daily cap (3) under concurrent burst allows strictly 3 and blocks 3 with 429.
    2. `/resume` on a partial recipe is NOT blocked when the UUID's new-task quota is exhausted.
    3. Global daily total cap (10) blocks new tasks across UUIDs once 10 tasks are created today.
    4. Natural-day rollover across midnight in `Asia/Shanghai` (within same UTC date) resets quotas.
    """
    from datetime import UTC, datetime

    from app.api.rate_limit import RateLimitExceededError, acquire_daily_generation_quota

    recipes_dir = tmp_path / "data" / "recipes"
    presets_dir = tmp_path / "data" / "presets"
    sandbox_tmp = tmp_path / "data" / "sandbox_tmp"
    sqlite_db = tmp_path / "data" / "master_chef.db"
    ckpt_db = tmp_path / "data" / "checkpoints.db"

    monkeypatch.setattr(settings, "recipes_dir", recipes_dir)
    monkeypatch.setattr(settings, "presets_dir", presets_dir)
    monkeypatch.setattr(settings, "sandbox_tmp_dir", sandbox_tmp)
    monkeypatch.setattr(settings, "sqlite_db_path", sqlite_db)
    monkeypatch.setattr(settings, "checkpoint_db_path", ckpt_db)
    monkeypatch.setattr(settings, "rate_limit_daily_per_uuid", 3)
    monkeypatch.setattr(settings, "rate_limit_daily_total", 10)
    monkeypatch.setattr(settings, "rate_limit_timezone", "Asia/Shanghai")

    # --- Part A: Unit check of Asia/Shanghai midnight rollover (UTC 15:59:55 -> 16:00:05) ---
    rollover_db = tmp_path / "rollover.db"
    before_shanghai_midnight = datetime(2026, 12, 25, 15, 59, 55, tzinfo=UTC)  # 23:59:55 +08:00
    after_shanghai_midnight = datetime(
        2026, 12, 25, 16, 0, 5, tzinfo=UTC
    )  # 00:00:05 +08:00 (12-26)
    roll_client = "aaaaaaaa-0000-4000-8000-000000000001"

    for idx in range(3):
        day_key = await acquire_daily_generation_quota(
            rollover_db,
            recipe_id=f"rcp_day1_{idx}",
            client_id=roll_client,
            now=before_shanghai_midnight,
        )
        assert day_key == "2026-12-25"

    with pytest.raises(RateLimitExceededError) as exc_info:
        await acquire_daily_generation_quota(
            rollover_db,
            recipe_id="rcp_day1_blocked",
            client_id=roll_client,
            now=before_shanghai_midnight,
        )
    assert exc_info.value.scope == "uuid_daily"
    assert exc_info.value.limit == 3
    assert 1 <= exc_info.value.retry_after_sec <= 10
    assert "免费" not in exc_info.value.detail

    # 10 seconds later (same UTC date 2026-12-25, but 2026-12-26 in Asia/Shanghai) -> quota resets!
    next_day_key = await acquire_daily_generation_quota(
        rollover_db,
        recipe_id="rcp_day2_ok",
        client_id=roll_client,
        now=after_shanghai_midnight,
    )
    assert next_day_key == "2026-12-26"

    # --- Part B: End-to-end API concurrency burst, /resume exemption, and global 10/day cap ---
    await init_database(sqlite_db)
    app = create_app()
    ckpt_mgr = CheckpointerManager(ckpt_db)
    await ckpt_mgr.start()
    repo = RecipeRepository(recipes_dir, presets_dir, sqlite_db)
    sandbox = LocalSubprocessSandboxRunner(base_tmp_dir=sandbox_tmp, timeout_sec=10)

    app.state.checkpointer_manager = ckpt_mgr
    app.state.recipe_graph = build_recipe_graph(checkpointer=ckpt_mgr.saver)
    app.state.repository = repo

    step2_should_succeed = False

    async def fast_structured_invoker(
        schema_cls: type[Any],
        _sys: str,
        user_prompt: str,
    ) -> Any:
        if schema_cls is RecipeOutline:
            return RecipeOutline(
                title="清炒土豆丝",
                ingredients=[IngredientItem(id="ing_01", name="土豆", amount="1 个", group="main")],
                steps=[
                    RecipeStepSpec(
                        stepIndex=1,
                        actionBadge="冲",
                        title="清水洗去淀粉",
                        summary="淘洗土豆丝。",
                        interactionIntent="点击土豆丝入锅",
                    ),
                    RecipeStepSpec(
                        stepIndex=2,
                        actionBadge="炒",
                        title="大火快炒断生",
                        summary="猛火脆炒出锅。",
                        interactionIntent="点击香醋烹入",
                    ),
                ],
            )
        if schema_cls is VisualSpec:
            return VisualSpec(
                primaryVessel="wok",
                vesselCenter=(320.0, 268.0),
                vesselRadius=150.0,
                colorPalette={"potato": "#E2A326"},
            )
        if schema_cls is StepScenePlan:
            step_idx = 2 if "Step 2" in user_prompt else 1
            target_id = f"layer_s{step_idx}_bowl"
            return StepScenePlan(
                stepIndex=step_idx,
                sceneOverview="快炒土豆丝",
                layers=[
                    PlannedLayerSpec(layerId="layer_flame", role="ambient", visualElements="火"),
                    PlannedLayerSpec(layerId="layer_wok", role="vessel", visualElements="锅"),
                    PlannedLayerSpec(
                        layerId=target_id,
                        role="hotspot_target",
                        visualElements="碗",
                        restCenter=(490.0, 130.0),
                    ),
                ],
                hotspot=StepHotspot(
                    targetLayerId=target_id,
                    label="点击下锅",
                    anchor=HotspotAnchor(x=490.0, y=130.0, radius=44.0),
                ),
                ambientLayers=[AmbientLayerLoop(layerId="layer_flame")],
                motionBeats=[
                    PlannedMotionBeat(
                        layerId=target_id,
                        keyframes=[
                            LayerKeyframe(at=0.0, x=0.0, y=0.0),
                            LayerKeyframe(at=1.0, x=-160.0, y=120.0, opacity=0.0),
                        ],
                    )
                ],
            )
        raise AssertionError(f"Unexpected schema: {schema_cls}")

    async def fast_coder_invoker(_sys: str, user_prompt: str) -> str:
        step_idx = 2 if "第 2 步" in user_prompt else 1
        target_id = f"layer_s{step_idx}_bowl"
        broken = step_idx == 2 and not step2_should_succeed
        return _make_step_drawsvg_code(step_idx, target_id, broken=broken)

    def fast_runtime_factory(
        *,
        recipe_id: str,
        event_queue: asyncio.Queue[SSEEnvelope | None],
        repository: RecipeRepository,
    ) -> AgentRuntime:
        return AgentRuntime(
            recipe_id=recipe_id,
            event_queue=event_queue,
            repository=repository,
            sandbox_runner=sandbox,
            max_retries=0,
            structured_invoker=fast_structured_invoker,
            coder_invoker=fast_coder_invoker,
        )

    app.state.runtime_factory = fast_runtime_factory

    uuid_1 = "10000000-0000-4000-8000-000000000001"
    uuid_2 = "20000000-0000-4000-8000-000000000002"
    uuid_3 = "30000000-0000-4000-8000-000000000003"
    uuid_4 = "40000000-0000-4000-8000-000000000004"
    uuid_5 = "50000000-0000-4000-8000-000000000005"

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Fire 6 concurrent /generate requests for uuid_1 -> strictly 3 x 200 and 3 x 429
            burst_responses = await asyncio.gather(
                *(
                    client.post(
                        "/api/v1/recipes/generate",
                        headers={"X-Client-Id": uuid_1},
                        json={"prompt": f"酸辣土豆丝做法 {i}"},
                    )
                    for i in range(6)
                )
            )
            ok_resps = [r for r in burst_responses if r.status_code == 200]
            limited_resps = [r for r in burst_responses if r.status_code == 429]
            assert len(ok_resps) == 3
            assert len(limited_resps) == 3

            sample_429 = limited_resps[0]
            assert sample_429.headers["X-RateLimit-Scope"] == "uuid_daily"
            assert sample_429.headers["X-RateLimit-Limit"] == "3"
            assert int(sample_429.headers["Retry-After"]) >= 1
            detail_uuid = sample_429.json()["detail"]
            assert "（3/3）" in detail_uuid
            assert "免费" not in detail_uuid

            # 2. Breakpoint /resume for uuid_1 still succeeds even though uuid_1 is at 3/3!
            first_events = _parse_sse_frames_like_frontend(ok_resps[0].text)
            partial_recipe_id = first_events[0].recipe_id
            assert first_events[-1].payload["status"] == "partial_completed"

            step2_should_succeed = True
            resume_resp = await client.post(
                f"/api/v1/recipes/{partial_recipe_id}/resume",
                headers={"X-Client-Id": uuid_1},
                json={"retryFallbackSteps": True},
            )
            assert resume_resp.status_code == 200
            resumed_events = _parse_sse_frames_like_frontend(resume_resp.text)
            assert resumed_events[-1].payload["status"] == "completed"

            # 3. Fill remaining global daily quota (currently 3 used; add 3 + 3 + 1 = 10 total)
            for uid, count in ((uuid_2, 3), (uuid_3, 3), (uuid_4, 1)):
                for n in range(count):
                    r = await client.post(
                        "/api/v1/recipes/generate",
                        headers={"X-Client-Id": uid},
                        json={"prompt": f"清炒土豆丝 {uid[:4]}-{n}"},
                    )
                    assert r.status_code == 200

            # 4. Now global daily total is 10/10 -> fresh uuid_5 is blocked by global_daily (429)
            global_blocked = await client.post(
                "/api/v1/recipes/generate",
                headers={"X-Client-Id": uuid_5},
                json={"prompt": "第 11 个超额任务"},
            )
            assert global_blocked.status_code == 429
            assert global_blocked.headers["X-RateLimit-Scope"] == "global_daily"
            assert global_blocked.headers["X-RateLimit-Limit"] == "10"
            detail_global = global_blocked.json()["detail"]
            assert "（10/10）" in detail_global
            assert "免费" not in detail_global
    finally:
        await ckpt_mgr.close()
