"""Node 3: StepWorkerSubgraph — Per-step Plan-then-Execute pipeline with checkpointed sub-nodes."""

import logging
import shutil
import time
from pathlib import Path
from typing import Any, Literal

import openai
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agent.llm import StructuredOutputParseError
from app.agent.prompts.templates import (
    STEP_CODER_SYSTEM_PROMPT,
    STEP_SCENE_PLANNER_SYSTEM_PROMPT,
    build_step_coder_repair_prompt,
    build_step_coder_user_prompt,
    build_step_planner_user_prompt,
)
from app.agent.runtime import get_runtime
from app.agent.state import StepWorkerOutputState, StepWorkerState
from app.config import settings
from app.sandbox.fallback import generate_fallback_step_artifacts
from app.schemas.recipe import (
    PlannedLayerSpec,
    PlannedMotionBeat,
    RecipeStepSpec,
    StepAssetBundle,
    StepScenePlan,
    VisualSpec,
)
from app.schemas.timeline import AmbientLayerLoop, HotspotAnchor, LayerKeyframe, StepHotspot

logger = logging.getLogger(__name__)

# Only transient LLM glitches or schema validation failures may degrade to default scene plan.
# Fatal errors (LLMConfigurationError, AuthenticationError, PermissionDenied, code bugs) propagate!
_RECOVERABLE_STEP_PLAN_ERRORS = (
    StructuredOutputParseError,
    ValidationError,
    TimeoutError,
    openai.APITimeoutError,
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
)

_IN_PLACE_ACTION_KEYWORDS = ("翻炒", "搅匀", "搅拌", "翻面", "盖盖", "焖煮", "颠锅", "收汁")
_POUR_ACTION_KEYWORDS = ("倒入", "下锅", "投入", "撒入", "淋入", "放入", "汇入", "滑入")


def _is_in_place_interaction(intent: str) -> bool:
    has_in_place = any(kw in intent for kw in _IN_PLACE_ACTION_KEYWORDS)
    has_pour = any(kw in intent for kw in _POUR_ACTION_KEYWORDS)
    return has_in_place and not has_pour


def build_default_scene_plan(
    step_spec: RecipeStepSpec,
    visual_spec: VisualSpec,
) -> StepScenePlan:
    """Synthesize a step-intent-aware valid StepScenePlan if LLM sub-planning degrades."""
    cx, cy = visual_spec.vessel_center
    in_place = _is_in_place_interaction(step_spec.interaction_intent)

    if in_place:
        target_id = "layer_wok_ingredients"
        anchor_x, anchor_y = cx, cy
        motion_beats = [
            PlannedMotionBeat(
                layerId="layer_wok_ingredients",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=0.35, x=-16.0, y=-12.0, rotate=9.0, scale=1.05, opacity=1.0),
                    LayerKeyframe(at=0.72, x=14.0, y=-6.0, rotate=-7.0, scale=1.03, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                ],
            ),
            PlannedMotionBeat(
                layerId="layer_spatula",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=22.0, y=-16.0, rotate=0.0, scale=1.0, opacity=0.9),
                    LayerKeyframe(at=0.45, x=-24.0, y=14.0, rotate=-22.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=0.95),
                ],
            ),
        ]
    else:
        target_id = "layer_action_bowl"
        anchor_x, anchor_y = 492.0, 130.0
        dx = round(cx - anchor_x, 1)
        dy = round((cy - 22.0) - anchor_y, 1)
        motion_beats = [
            PlannedMotionBeat(
                layerId="layer_action_bowl",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=0.38, x=dx, y=dy, rotate=-34.0, scale=0.95, opacity=1.0),
                    LayerKeyframe(
                        at=0.62, x=dx, y=dy + 12.0, rotate=-44.0, scale=0.85, opacity=0.0
                    ),
                ],
            ),
            PlannedMotionBeat(
                layerId="layer_wok_ingredients",
                ease="easeOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=0.0, y=-14.0, rotate=0.0, scale=0.78, opacity=0.35),
                    LayerKeyframe(at=0.38, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=0.74, x=-12.0, y=-8.0, rotate=8.0, scale=1.04, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=1.0),
                ],
            ),
            PlannedMotionBeat(
                layerId="layer_spatula",
                ease="easeInOut",
                keyframes=[
                    LayerKeyframe(at=0.0, x=20.0, y=-16.0, rotate=0.0, scale=1.0, opacity=0.85),
                    LayerKeyframe(at=0.46, x=-22.0, y=14.0, rotate=-18.0, scale=1.0, opacity=1.0),
                    LayerKeyframe(at=1.0, x=0.0, y=0.0, rotate=0.0, scale=1.0, opacity=0.95),
                ],
            ),
        ]

    layers = [
        PlannedLayerSpec(
            layerId="layer_flame",
            role="ambient",
            visualElements="灶火或蒸汽微动层",
            primaryColors=["#E2A326", "#C63A1C"],
            restCenter=(cx, cy + 95.0),
        ),
        PlannedLayerSpec(
            layerId="layer_vessel",
            role="vessel",
            visualElements="中心主锅具或备料容器",
            primaryColors=["#2A1D17", "#6E584B"],
            restCenter=(cx, cy),
        ),
        PlannedLayerSpec(
            layerId="layer_wok_ingredients",
            role="hotspot_target" if in_place else "animated_prop",
            visualElements=f"锅内核心食材群组：{step_spec.title}",
            primaryColors=["#D8893E", "#C63A1C", "#3F7A31"],
            restCenter=(cx, cy),
        ),
        PlannedLayerSpec(
            layerId="layer_spatula",
            role="animated_prop",
            visualElements="翻炒锅铲或调料工具",
            primaryColors=["#D8CABB", "#C9B79C"],
            restCenter=(cx + 48.0, cy - 42.0),
        ),
    ]
    if not in_place:
        layers.append(
            PlannedLayerSpec(
                layerId="layer_action_bowl",
                role="hotspot_target",
                visualElements="右上角待点击触发的备料碗碟",
                primaryColors=["#FFF8EA", "#E2A326"],
                restCenter=(anchor_x, anchor_y),
            )
        )

    return StepScenePlan(
        stepIndex=step_spec.step_index,
        sceneOverview=f"第 {step_spec.step_index:02d} 步《{step_spec.title}》标准灶台交互场景",
        staticBackdropNotes="640x460 墨黑灶台背景 (#1B1412) 与炉火暖光渐变",
        layers=layers,
        hotspot=StepHotspot(
            targetLayerId=target_id,
            label=step_spec.interaction_intent[:28] or f"点击执行：{step_spec.title}",
            anchor=HotspotAnchor(x=anchor_x, y=anchor_y, radius=45.0),
            highlightColor="#E2A326",
        ),
        ambientLayers=[
            AmbientLayerLoop(
                layerId="layer_flame",
                loopType="pulse" if step_spec.heat_level != "none" else "float",
                scaleRange=(0.95, 1.05),
                opacityRange=(0.82, 1.0),
                periodSec=0.85,
            )
        ],
        motionBeats=motion_beats,
        defaultDurationSec=3.6,
    )


async def step_planner_node(state: StepWorkerState) -> dict[str, Any]:
    """Sub-node 1: Formulate and lock `StepScenePlan` before writing any Python code."""
    recipe_id = state["worker_recipe_id"]
    step_spec = state["worker_step_spec"]
    visual_spec = state["worker_visual_spec"]
    step_index = step_spec.step_index
    runtime = get_runtime(recipe_id)

    # Check if already completed on disk during a breakpoint resume run
    if not state.get("force_regenerate", False):
        persisted = await runtime.repository.load_manifest(recipe_id)
        if persisted and step_index in persisted.step_assets:
            existing_bundle = persisted.step_assets[step_index]
            if not existing_bundle.is_fallback:
                return {"reused_bundle": existing_bundle}

    started = time.perf_counter()
    logger.info("[%s] Step %02d step_planner started", recipe_id, step_index)
    await runtime.emit(
        "node_status",
        {
            "node": "step_planner",
            "stepIndex": step_index,
            "status": "started",
        },
    )

    planner_prompt = build_step_planner_user_prompt(
        state["worker_recipe_title"],
        step_spec,
        visual_spec,
    )
    is_fallback_plan = False
    plan_warnings: list[str] = []

    try:
        async with runtime.limiter.slot(step_index):
            scene_plan = await runtime.invoke_structured(
                StepScenePlan,
                STEP_SCENE_PLANNER_SYSTEM_PROMPT,
                planner_prompt,
            )
        scene_plan.step_index = step_index
    except _RECOVERABLE_STEP_PLAN_ERRORS as exc:
        is_fallback_plan = True
        warn_msg = (
            f"Step {step_index:02d} sub-plan degraded to default template "
            f"({type(exc).__name__}: {exc})"
        )
        logger.warning(warn_msg)
        plan_warnings.append(warn_msg)
        scene_plan = build_default_scene_plan(step_spec, visual_spec)

    duration_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "[%s] Step %02d step_planner completed in %dms (fallback=%s, layers=%d, hotspot=%s)",
        recipe_id,
        step_index,
        duration_ms,
        is_fallback_plan,
        len(scene_plan.layers),
        scene_plan.hotspot.target_layer_id,
    )
    status_payload: dict[str, Any] = {
        "node": "step_planner",
        "stepIndex": step_index,
        "status": "completed",
        "durationMs": duration_ms,
        "isFallbackPlan": is_fallback_plan,
        "scenePlan": scene_plan.model_dump(by_alias=True),
    }
    if plan_warnings:
        status_payload["warning"] = plan_warnings[0]

    await runtime.emit("node_status", status_payload)

    update: dict[str, Any] = {
        "scene_plan": scene_plan,
        "attempt": 0,
        "max_attempts": 1 + runtime.max_retries,
        "is_fallback": False,
        "reused_bundle": None,
    }
    if plan_warnings:
        update["errors"] = plan_warnings
    return update


def route_after_step_planner(
    state: StepWorkerState,
) -> Literal["step_persister", "step_coder"]:
    """Skip straight to persister if resuming an already-validated non-fallback step."""
    if state.get("reused_bundle") is not None:
        return "step_persister"
    return "step_coder"


async def step_coder_node(state: StepWorkerState) -> dict[str, Any]:
    """Sub-node 2: Generate or repair Python `drawsvg` code guided by `StepScenePlan`."""
    recipe_id = state["worker_recipe_id"]
    step_spec = state["worker_step_spec"]
    visual_spec = state["worker_visual_spec"]
    scene_plan = state.get("scene_plan") or build_default_scene_plan(step_spec, visual_spec)
    step_index = step_spec.step_index
    next_attempt = int(state.get("attempt", 0)) + 1
    max_attempts = int(state.get("max_attempts", 1 + settings.sandbox_max_retries))
    prev_code = state.get("current_code", "")
    runtime = get_runtime(recipe_id)

    use_repair_prompt = next_attempt > 1 and bool(prev_code.strip())
    if not use_repair_prompt:
        user_prompt = build_step_coder_user_prompt(
            state["worker_recipe_title"],
            step_spec,
            visual_spec,
            scene_plan,
        )
    else:
        user_prompt = build_step_coder_repair_prompt(
            state["worker_recipe_title"],
            step_spec,
            visual_spec,
            scene_plan,
            prev_code,
            state.get("last_error_stage") or "unknown",
            state.get("last_error") or "Validation failed",
            next_attempt,
        )

    logger.info(
        "[%s] Step %02d step_coder attempt %d/%d waiting/starting (mode=%s, prev_stage=%s)",
        recipe_id,
        step_index,
        next_attempt,
        max_attempts,
        "repair" if use_repair_prompt else "initial",
        state.get("last_error_stage") or "none",
    )
    started = time.perf_counter()
    try:
        async with runtime.limiter.slot(step_index):
            slot_acquired_ms = int((time.perf_counter() - started) * 1000)
            llm_started = time.perf_counter()
            logger.info(
                "[%s] Step %02d step_coder attempt %d/%d invoking Coder LLM (queue_wait=%dms)",
                recipe_id,
                step_index,
                next_attempt,
                max_attempts,
                slot_acquired_ms,
            )
            python_code = await runtime.invoke_coder(STEP_CODER_SYSTEM_PROMPT, user_prompt)
    except _RECOVERABLE_STEP_PLAN_ERRORS as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        err_msg = (
            f"Coder model invocation failed ({type(exc).__name__} after {elapsed_ms}ms): {exc}"
        )
        logger.warning(
            "[%s] Step %02d step_coder attempt %d/%d failed after %dms (%s): %s",
            recipe_id,
            step_index,
            next_attempt,
            max_attempts,
            elapsed_ms,
            type(exc).__name__,
            exc,
            exc_info=True,
        )
        return {
            "attempt": next_attempt,
            "current_code": "",
            "last_error_stage": "llm_error",
            "last_error": err_msg,
        }

    llm_elapsed_ms = int((time.perf_counter() - llm_started) * 1000)
    logger.info(
        "[%s] Step %02d step_coder attempt %d/%d generated %d chars in %dms",
        recipe_id,
        step_index,
        next_attempt,
        max_attempts,
        len(python_code),
        llm_elapsed_ms,
    )

    await runtime.emit(
        "step_code_generated",
        {
            "stepIndex": step_index,
            "attempt": next_attempt,
            "pythonCode": python_code,
        },
    )

    return {
        "scene_plan": scene_plan,
        "attempt": next_attempt,
        "current_code": python_code,
    }


async def step_sandbox_exec_node(state: StepWorkerState) -> dict[str, Any]:
    """Sub-node 3: Execute generated Python script inside the 3-layer restricted sandbox."""
    recipe_id = state["worker_recipe_id"]
    step_spec = state["worker_step_spec"]
    step_index = step_spec.step_index
    attempt = int(state.get("attempt", 1))
    max_attempts = int(state.get("max_attempts", 1))
    python_code = state.get("current_code", "")
    scene_plan = state.get("scene_plan")
    runtime = get_runtime(recipe_id)

    if not python_code.strip():
        err_msg = state.get("last_error") or "Coder model returned empty Python script"
        err_stage = state.get("last_error_stage") or "empty_code"
        will_retry = attempt < max_attempts
        logger.warning(
            "[%s] Step %02d attempt %d/%d skipped sandbox (%s, will_retry=%s): %s",
            recipe_id,
            step_index,
            attempt,
            max_attempts,
            err_stage,
            will_retry,
            err_msg,
        )
        await runtime.emit(
            "step_sandbox_error",
            {
                "stepIndex": step_index,
                "attempt": attempt,
                "errorStage": err_stage,
                "error": err_msg,
                "willRetry": will_retry,
                "executionMs": 0,
            },
        )
        return {
            "validated_svg_path": None,
            "validated_timeline": None,
            "execution_ms": 0,
            "last_error_stage": err_stage,
            "last_error": err_msg,
        }

    required_ids = {scene_plan.hotspot.target_layer_id} if scene_plan else None
    async with runtime.limiter.slot(step_index):
        result = await runtime.sandbox_runner.execute_step_script(
            recipe_id=recipe_id,
            step_index=step_index,
            attempt=attempt,
            python_code=python_code,
            required_layer_ids=required_ids,
        )

    if result.success and result.svg_path is not None and result.timeline is not None:
        logger.info(
            "[%s] Step %02d sandbox validation succeeded on attempt %d/%d (%dms)",
            recipe_id,
            step_index,
            attempt,
            max_attempts,
            result.execution_ms,
        )
        return {
            "validated_svg_path": str(result.svg_path),
            "validated_timeline": result.timeline,
            "execution_ms": result.execution_ms,
            "last_error_stage": None,
            "last_error": None,
            "is_fallback": False,
        }

    will_retry = attempt < max_attempts
    concise_err = (result.stderr or "Unknown sandbox validation failure").strip()[-1500:]
    logger.warning(
        "[%s] Step %02d sandbox failed on attempt %d/%d (stage=%s, will_retry=%s, %dms): %s",
        recipe_id,
        step_index,
        attempt,
        max_attempts,
        result.error_stage or "sandbox_error",
        will_retry,
        result.execution_ms,
        concise_err[:400],
    )
    await runtime.emit(
        "step_sandbox_error",
        {
            "stepIndex": step_index,
            "attempt": attempt,
            "errorStage": result.error_stage or "sandbox_error",
            "error": concise_err,
            "willRetry": will_retry,
            "executionMs": result.execution_ms,
        },
    )

    return {
        "validated_svg_path": None,
        "validated_timeline": None,
        "execution_ms": result.execution_ms,
        "last_error_stage": result.error_stage or "sandbox_error",
        "last_error": concise_err,
    }


def route_after_sandbox(
    state: StepWorkerState,
) -> Literal["step_persister", "step_coder", "step_fallback"]:
    """Decide whether to persist, loop back for self-healing repair, or trigger fallback."""
    if state.get("validated_svg_path") and state.get("validated_timeline") is not None:
        return "step_persister"
    attempt = int(state.get("attempt", 1))
    max_attempts = int(state.get("max_attempts", 1))
    if attempt < max_attempts:
        return "step_coder"
    return "step_fallback"


async def step_fallback_node(state: StepWorkerState) -> dict[str, Any]:
    """Sub-node 3b: Render plan-aware deterministic drawsvg fallback when retries exhaust."""
    recipe_id = state["worker_recipe_id"]
    step_spec = state["worker_step_spec"]
    visual_spec = state["worker_visual_spec"]
    scene_plan = state.get("scene_plan")
    step_index = step_spec.step_index

    fallback_dir = (
        settings.sandbox_tmp_dir / recipe_id / f"step_{step_index:02d}_fallback"
    ).resolve()
    svg_path, _, timeline, fallback_code = generate_fallback_step_artifacts(
        work_dir=fallback_dir,
        step_spec=step_spec,
        visual_spec=visual_spec,
        scene_plan=scene_plan,
    )
    err_summary = (
        f"Step {step_index:02d} degraded to fallback template after {state.get('attempt', 1)} "
        f"attempts (last stage: {state.get('last_error_stage')})"
    )
    logger.warning("[%s] %s", recipe_id, err_summary)
    return {
        "validated_svg_path": str(svg_path),
        "validated_timeline": timeline,
        "current_code": state.get("current_code") or fallback_code,
        "is_fallback": True,
        "errors": [err_summary],
    }


async def step_persister_node(state: StepWorkerState) -> dict[str, Any]:
    """Sub-node 4: Persist `step_XX.svg`, update `manifest.json`, and emit `step_asset_ready`."""
    recipe_id = state["worker_recipe_id"]
    step_spec = state["worker_step_spec"]
    step_index = step_spec.step_index
    runtime = get_runtime(recipe_id)

    reused = state.get("reused_bundle")
    if reused is not None:
        await runtime.emit(
            "step_asset_ready",
            {**reused.model_dump(by_alias=True), "resumed": True},
        )
        return {"completed_steps": [reused]}

    svg_source_str = state.get("validated_svg_path")
    timeline = state.get("validated_timeline")
    if not svg_source_str or timeline is None:
        raise RuntimeError(f"Step {step_index} reached persister without validated artifacts")

    svg_url = runtime.repository.persist_step_svg(
        recipe_id,
        step_index,
        Path(svg_source_str),
    )

    attempt = int(state.get("attempt", 1))
    bundle = StepAssetBundle(
        stepIndex=step_index,
        svgUrl=svg_url,
        timeline=timeline,
        scenePlan=state.get("scene_plan"),
        pythonCode=state.get("current_code", ""),
        executionMs=int(state.get("execution_ms", 0)),
        retryCount=max(0, attempt - 1),
        isFallback=bool(state.get("is_fallback", False)),
    )

    await runtime.repository.register_step_asset(
        recipe_id,
        bundle,
        metrics=runtime.snapshot_metrics(),
    )

    # Clean up temporary sandbox attempt directories for this step AFTER permanent write
    recipe_tmp_root = settings.sandbox_tmp_dir / recipe_id
    if recipe_tmp_root.exists():
        for tmp_sub in recipe_tmp_root.glob(f"step_{step_index:02d}_*"):
            shutil.rmtree(tmp_sub, ignore_errors=True)

    await runtime.emit(
        "step_asset_ready",
        bundle.model_dump(by_alias=True),
    )

    return {"completed_steps": [bundle]}


def build_step_worker_subgraph() -> Any:
    """Compile the per-step Plan-then-Execute LangGraph subgraph."""
    builder = StateGraph(StepWorkerState, output_schema=StepWorkerOutputState)

    builder.add_node("step_planner", step_planner_node)
    builder.add_node("step_coder", step_coder_node)
    builder.add_node("step_sandbox_exec", step_sandbox_exec_node)
    builder.add_node("step_fallback", step_fallback_node)
    builder.add_node("step_persister", step_persister_node)

    builder.add_edge(START, "step_planner")
    builder.add_conditional_edges(
        "step_planner",
        route_after_step_planner,
        ["step_persister", "step_coder"],
    )
    builder.add_edge("step_coder", "step_sandbox_exec")
    builder.add_conditional_edges(
        "step_sandbox_exec",
        route_after_sandbox,
        ["step_persister", "step_coder", "step_fallback"],
    )
    builder.add_edge("step_fallback", "step_persister")
    builder.add_edge("step_persister", END)

    return builder.compile()


async def generate_step_asset_node(worker_state: StepWorkerState) -> dict[str, Any]:
    """Direct single-step helper invoking the compiled Plan-then-Execute subgraph."""
    subgraph = build_step_worker_subgraph()
    result = await subgraph.ainvoke(worker_state)
    return {
        "completed_steps": result.get("completed_steps", []),
        "errors": result.get("errors", []),
    }
