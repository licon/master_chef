"""REST endpoints for recipe history, preset demos, manifest retrieval, and checkpoints."""

from fastapi import APIRouter, HTTPException, Request

from app.agent.checkpointer import inspect_recipe_checkpoints
from app.agent.runtime import get_active_runtime
from app.schemas.events import CheckpointSummary
from app.schemas.recipe import RecipeManifest, RecipeSummary
from app.storage.repository import InvalidRecipeIdError, validate_recipe_id

router = APIRouter()


@router.get("", response_model=list[RecipeSummary])
async def list_recipes(request: Request) -> list[RecipeSummary]:
    """Return preset demo recipes and locally persisted user-generated recipes."""
    from app.main import ensure_app_services

    _, repository = await ensure_app_services(request.app)
    return await repository.list_summaries()


@router.get("/{recipe_id}", response_model=RecipeManifest)
async def get_recipe_manifest(recipe_id: str, request: Request) -> RecipeManifest:
    """Load the full persisted manifest and step timelines for a recipe."""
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
    return manifest


@router.get("/{recipe_id}/checkpoints", response_model=list[CheckpointSummary])
async def get_recipe_checkpoints(
    recipe_id: str,
    request: Request,
) -> list[CheckpointSummary]:
    """Return the persisted LangGraph superstep checkpoint history for `recipe_id`."""
    from app.main import ensure_app_services

    try:
        validate_recipe_id(recipe_id)
    except InvalidRecipeIdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    compiled_graph, repository = await ensure_app_services(request.app)
    checkpoints = await inspect_recipe_checkpoints(compiled_graph, recipe_id)
    if not checkpoints:
        manifest = await repository.load_manifest(recipe_id)
        if manifest is None:
            raise HTTPException(
                status_code=404,
                detail=f"No checkpoints or manifest found for recipe '{recipe_id}'",
            )
    return checkpoints
