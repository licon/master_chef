"""SSE endpoints for progressive LangGraph recipe generation and checkpoint breakpoint resume."""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from app.agent.runtime import (
    AgentRuntime,
    DuplicateRecipeStreamError,
    bind_current_runtime,
    register_runtime,
    reset_current_runtime,
    unregister_runtime,
)
from app.agent.state import RecipeGraphState
from app.api.client_id import require_client_id
from app.api.rate_limit import RateLimitExceededError, acquire_daily_generation_quota
from app.schemas.events import GenerateRecipeRequest, ResumeRecipeRequest, SSEEnvelope
from app.storage.repository import InvalidRecipeIdError, RecipeRepository, validate_recipe_id

router = APIRouter()
logger = logging.getLogger(__name__)


def _create_runtime(
    app: Any,
    recipe_id: str,
    event_queue: asyncio.Queue[SSEEnvelope | None],
    repository: RecipeRepository,
) -> AgentRuntime:
    """Instantiate AgentRuntime, honoring optional `app.state.runtime_factory` in tests."""
    factory: Callable[..., AgentRuntime] | None = getattr(app.state, "runtime_factory", None)
    if factory is not None:
        return factory(
            recipe_id=recipe_id,
            event_queue=event_queue,
            repository=repository,
        )
    return AgentRuntime(
        recipe_id=recipe_id,
        event_queue=event_queue,
        repository=repository,
    )


async def _drain_queue_as_sse(
    runtime: AgentRuntime,
    event_queue: asyncio.Queue[SSEEnvelope | None],
    worker_task: asyncio.Task[None],
) -> AsyncIterator[dict[str, str]]:
    """Drain `SSEEnvelope` items from `event_queue` until `None` sentinel, cleaning up on abort."""
    try:
        while True:
            envelope = await event_queue.get()
            if envelope is None:
                break
            yield {
                "event": envelope.event,
                "data": envelope.model_dump_json(by_alias=True),
            }
    finally:
        if not worker_task.done():
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
        unregister_runtime(runtime.recipe_id, runtime)


@router.post("/generate")
async def generate_recipe_stream(
    payload: GenerateRecipeRequest,
    request: Request,
    client_id: Annotated[str, Depends(require_client_id)],
) -> EventSourceResponse:
    """Accept a one-sentence cooking prompt and return a progressive `\n\n`-framed SSE stream."""
    from app.main import ensure_app_services

    compiled_graph, repository = await ensure_app_services(request.app)
    date_tag = datetime.now(UTC).strftime("%Y%m%d")
    recipe_id = f"rcp_{date_tag}_{uuid.uuid4().hex[:8]}"

    event_queue: asyncio.Queue[SSEEnvelope | None] = asyncio.Queue()
    runtime = _create_runtime(request.app, recipe_id, event_queue, repository)
    try:
        register_runtime(runtime)
    except DuplicateRecipeStreamError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    try:
        await acquire_daily_generation_quota(
            repository.db_path,
            recipe_id=recipe_id,
            client_id=client_id,
        )
    except RateLimitExceededError as exc:
        unregister_runtime(runtime.recipe_id, runtime)
        logger.warning(
            "[%s] Blocked recipe generation by rate limit "
            "(scope=%s, client_id=%s, used=%d/%d, date=%s)",
            recipe_id,
            exc.scope,
            client_id,
            exc.used,
            exc.limit,
            exc.date_key,
        )
        raise HTTPException(
            status_code=429,
            detail=exc.detail,
            headers={
                "Retry-After": str(exc.retry_after_sec),
                "X-RateLimit-Scope": exc.scope,
                "X-RateLimit-Limit": str(exc.limit),
            },
        ) from exc
    except BaseException:
        unregister_runtime(runtime.recipe_id, runtime)
        raise

    async def _run_generation() -> None:
        runtime.reset_timer()
        ctx_token = bind_current_runtime(runtime)
        try:
            logger.info(
                "[%s] Starting recipe generation stream (prompt=%r)",
                recipe_id,
                payload.prompt,
            )
            await runtime.emit(
                "session_created",
                {
                    "recipeId": recipe_id,
                    "prompt": payload.prompt,
                    "resumed": False,
                    "metrics": runtime.snapshot_metrics().model_dump(by_alias=True),
                },
            )
            initial_state = RecipeGraphState(
                recipe_id=recipe_id,
                owner_id=client_id,
                source_prompt=payload.prompt,
                outline=None,
                visual_spec=None,
                target_step_indices=[],
                completed_steps=[],
                errors=[],
                status="generating",
            )
            config = {"configurable": {"thread_id": recipe_id}}
            final_state = await compiled_graph.ainvoke(initial_state, config=config)

            manifest = await repository.load_manifest(recipe_id)
            ready_steps = len(manifest.step_assets) if manifest else 0
            total_steps = len(manifest.outline.steps) if manifest else 0
            final_status = manifest.status if manifest else str(final_state.get("status", "failed"))
            logger.info(
                "[%s] Recipe generation finished (status=%s, ready_steps=%d/%d)",
                recipe_id,
                final_status,
                ready_steps,
                total_steps,
            )

            final_metrics = (
                manifest.metrics.model_dump(by_alias=True)
                if manifest and manifest.metrics is not None
                else runtime.snapshot_metrics().model_dump(by_alias=True)
            )

            if final_status == "failed" and total_steps == 0:
                await runtime.emit(
                    "generation_failed",
                    {
                        "error": "Recipe generation completed without valid steps",
                        "errors": final_state.get("errors", []),
                        "metrics": final_metrics,
                    },
                )
            else:
                await runtime.emit(
                    "generation_completed",
                    {
                        "recipeId": recipe_id,
                        "status": final_status,
                        "readySteps": ready_steps,
                        "totalSteps": total_steps,
                        "recipeUrl": f"/recipes/{recipe_id}",
                        "errors": final_state.get("errors", []),
                        "metrics": final_metrics,
                    },
                )
        except asyncio.CancelledError:
            with suppress(Exception):
                await asyncio.shield(
                    repository.update_metrics(recipe_id, runtime.snapshot_metrics())
                )
            raise
        except Exception as exc:
            logger.exception(
                "[%s] Recipe generation failed (%s): %s",
                recipe_id,
                type(exc).__name__,
                exc,
            )
            err_metrics = runtime.snapshot_metrics()
            with suppress(Exception):
                await repository.finalize_manifest(recipe_id, "failed", metrics=err_metrics)
            await runtime.emit(
                "generation_failed",
                {
                    "error": str(exc),
                    "errorType": type(exc).__name__,
                    "metrics": err_metrics.model_dump(by_alias=True),
                },
            )
        finally:
            reset_current_runtime(ctx_token)
            await event_queue.put(None)

    worker_task = asyncio.create_task(_run_generation())
    return EventSourceResponse(
        _drain_queue_as_sse(runtime, event_queue, worker_task),
        sep="\n",
        ping=15,
    )


@router.post("/{recipe_id}/resume")
async def resume_recipe_stream(
    recipe_id: str,
    request: Request,
    client_id: Annotated[str, Depends(require_client_id)],
    options: Annotated[ResumeRecipeRequest | None, Body()] = None,
) -> EventSourceResponse:
    """Resume an interrupted or partial recipe build from SQLite checkpoint & persisted manifest."""
    from app.main import ensure_app_services

    try:
        validate_recipe_id(recipe_id)
    except InvalidRecipeIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    compiled_graph, repository = await ensure_app_services(request.app)
    resume_opts = options or ResumeRecipeRequest()
    config = {"configurable": {"thread_id": recipe_id}}

    manifest = await repository.load_manifest(recipe_id)
    snapshot = await compiled_graph.aget_state(config)
    has_checkpoint = bool(snapshot and snapshot.values)

    if manifest is None and not has_checkpoint:
        raise HTTPException(
            status_code=404,
            detail=f"Recipe '{recipe_id}' has no persisted manifest or checkpoint to resume",
        )
    if manifest is not None and manifest.is_preset:
        raise HTTPException(
            status_code=400,
            detail="Built-in preset recipes cannot be resumed or regenerated",
        )

    ckpt_owner = snapshot.values.get("owner_id") if has_checkpoint else None
    record_owner_id = (manifest.owner_id if manifest is not None else None) or (
        str(ckpt_owner) if ckpt_owner else None
    )
    if not record_owner_id or record_owner_id != client_id:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: only the creator browser session can resume this recipe",
        )

    event_queue: asyncio.Queue[SSEEnvelope | None] = asyncio.Queue()
    runtime = _create_runtime(request.app, recipe_id, event_queue, repository)
    try:
        register_runtime(runtime)
    except DuplicateRecipeStreamError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    async def _run_resume() -> None:
        runtime.seed_metrics(manifest.metrics if manifest is not None else None)
        ctx_token = bind_current_runtime(runtime)
        try:
            pending_nodes = list(snapshot.next or ()) if snapshot else []
            logger.info(
                "[%s] Resuming recipe stream (pending_nodes=%s, retry_fallback=%s)",
                recipe_id,
                pending_nodes,
                resume_opts.retry_fallback_steps,
            )
            await runtime.emit(
                "session_created",
                {
                    "recipeId": recipe_id,
                    "resumed": True,
                    "pendingCheckpointNodes": pending_nodes,
                    "metrics": runtime.snapshot_metrics().model_dump(by_alias=True),
                },
            )

            # Replay already persisted outline, visual spec, and valid non-fallback steps
            if manifest is not None:
                await runtime.emit(
                    "recipe_outline_ready",
                    {"outline": manifest.outline.model_dump(by_alias=True), "resumed": True},
                )
                if manifest.visual_spec is not None:
                    await runtime.emit(
                        "visual_spec_ready",
                        {
                            "visualSpec": manifest.visual_spec.model_dump(by_alias=True),
                            "resumed": True,
                        },
                    )
                for step_idx in sorted(manifest.step_assets):
                    bundle = manifest.step_assets[step_idx]
                    if not (bundle.is_fallback and resume_opts.retry_fallback_steps):
                        await runtime.emit(
                            "step_asset_ready",
                            {**bundle.model_dump(by_alias=True), "resumed": True},
                        )

            if pending_nodes:
                final_state = await compiled_graph.ainvoke(None, config=config)
            elif manifest is not None:
                missing_or_fallback = [
                    step.step_index
                    for step in manifest.outline.steps
                    if step.step_index not in manifest.step_assets
                    or (
                        resume_opts.retry_fallback_steps
                        and manifest.step_assets[step.step_index].is_fallback
                    )
                ]
                if not missing_or_fallback and manifest.status == "completed":
                    final_state = {"status": "completed", "errors": []}
                else:
                    await repository.finalize_manifest(recipe_id, "generating")
                    resume_state = RecipeGraphState(
                        recipe_id=recipe_id,
                        owner_id=record_owner_id,
                        source_prompt=manifest.source_prompt,
                        outline=manifest.outline,
                        visual_spec=manifest.visual_spec,
                        target_step_indices=missing_or_fallback,
                        completed_steps=[],
                        errors=[],
                        status="generating",
                    )
                    final_state = await compiled_graph.ainvoke(resume_state, config=config)
            else:
                ckpt_vals = snapshot.values if snapshot else {}
                resume_state = RecipeGraphState(
                    recipe_id=recipe_id,
                    owner_id=record_owner_id,
                    source_prompt=str(ckpt_vals.get("source_prompt", "")),
                    outline=ckpt_vals.get("outline"),
                    visual_spec=ckpt_vals.get("visual_spec"),
                    target_step_indices=[],
                    completed_steps=[],
                    errors=[],
                    status="generating",
                )
                final_state = await compiled_graph.ainvoke(resume_state, config=config)

            updated_manifest = await repository.load_manifest(recipe_id)
            ready_steps = len(updated_manifest.step_assets) if updated_manifest else 0
            total_steps = len(updated_manifest.outline.steps) if updated_manifest else 0
            final_status = (
                updated_manifest.status
                if updated_manifest
                else str(final_state.get("status", "failed"))
            )

            final_resume_metrics = (
                updated_manifest.metrics.model_dump(by_alias=True)
                if updated_manifest and updated_manifest.metrics is not None
                else runtime.snapshot_metrics().model_dump(by_alias=True)
            )

            await runtime.emit(
                "generation_completed",
                {
                    "recipeId": recipe_id,
                    "status": final_status,
                    "readySteps": ready_steps,
                    "totalSteps": total_steps,
                    "recipeUrl": f"/recipes/{recipe_id}",
                    "resumed": True,
                    "errors": final_state.get("errors", []),
                    "metrics": final_resume_metrics,
                },
            )
        except asyncio.CancelledError:
            with suppress(Exception):
                await asyncio.shield(
                    repository.update_metrics(recipe_id, runtime.snapshot_metrics())
                )
            raise
        except Exception as exc:
            logger.exception(
                "[%s] Recipe resume failed (%s): %s",
                recipe_id,
                type(exc).__name__,
                exc,
            )
            err_metrics = runtime.snapshot_metrics()
            with suppress(Exception):
                await repository.finalize_manifest(recipe_id, "failed", metrics=err_metrics)
            await runtime.emit(
                "generation_failed",
                {
                    "error": str(exc),
                    "errorType": type(exc).__name__,
                    "resumed": True,
                    "metrics": err_metrics.model_dump(by_alias=True),
                },
            )
        finally:
            reset_current_runtime(ctx_token)
            await event_queue.put(None)

    worker_task = asyncio.create_task(_run_resume())
    return EventSourceResponse(
        _drain_queue_as_sse(runtime, event_queue, worker_task),
        sep="\n",
        ping=15,
    )
