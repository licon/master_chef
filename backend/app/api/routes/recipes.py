"""REST endpoints for recipe history, preset demos, manifest retrieval, and checkpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.agent.checkpointer import inspect_recipe_checkpoints
from app.agent.runtime import get_active_runtime
from app.api.client_id import optional_client_id
from app.schemas.events import CheckpointSummary
from app.schemas.recipe import RecipeManifestResponse, RecipeSummary
from app.storage.repository import InvalidRecipeIdError, validate_recipe_id

router = APIRouter()


@router.get("", response_model=list[RecipeSummary])
async def list_recipes(
    request: Request,
    client_id: Annotated[str | None, Depends(optional_client_id)] = None,
) -> list[RecipeSummary]:
    """Return preset demo recipes and user-generated recipes belonging to `client_id`."""
    from app.main import ensure_app_services

    _, repository = await ensure_app_services(request.app)
    return await repository.list_summaries(owner_id=client_id)


@router.get("/{recipe_id}", response_model=RecipeManifestResponse)
async def get_recipe_manifest(
    recipe_id: str,
    request: Request,
    client_id: Annotated[str | None, Depends(optional_client_id)] = None,
) -> RecipeManifestResponse:
    """Load the full persisted manifest (read-only link shareable, raw `ownerId` stripped)."""
    from app.main import ensure_app_services

    try:
        validate_recipe_id(recipe_id)
    except InvalidRecipeIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _, repository = await ensure_app_services(request.app)
    manifest = await repository.load_manifest(recipe_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail=f"Recipe '{recipe_id}' not found")
    active_runtime = get_active_runtime(recipe_id)
    if active_runtime is not None:
        manifest.metrics = active_runtime.snapshot_metrics()
    return RecipeManifestResponse.from_manifest(manifest, viewer_client_id=client_id)


@router.get("/{recipe_id}/checkpoints", response_model=list[CheckpointSummary])
async def get_recipe_checkpoints(
    recipe_id: str,
    request: Request,
    client_id: Annotated[str | None, Depends(optional_client_id)] = None,
) -> list[CheckpointSummary]:
    """Return the persisted LangGraph superstep checkpoint history for `recipe_id` (owner-only)."""
    from app.main import ensure_app_services

    try:
        validate_recipe_id(recipe_id)
    except InvalidRecipeIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    compiled_graph, repository = await ensure_app_services(request.app)
    manifest = await repository.load_manifest(recipe_id)
    config = {"configurable": {"thread_id": recipe_id}}
    snapshot = await compiled_graph.aget_state(config)
    has_checkpoint = bool(snapshot and snapshot.values)

    if manifest is None and not has_checkpoint:
        raise HTTPException(
            status_code=404,
            detail=f"No checkpoints or manifest found for recipe '{recipe_id}'",
        )

    if manifest is None or not manifest.is_preset:
        ckpt_owner = snapshot.values.get("owner_id") if has_checkpoint else None
        record_owner_id = (manifest.owner_id if manifest is not None else None) or (
            str(ckpt_owner) if ckpt_owner else None
        )
        if not record_owner_id or client_id is None or record_owner_id != client_id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden: only the creator browser session can inspect checkpoints",
            )

    return await inspect_recipe_checkpoints(compiled_graph, recipe_id)
