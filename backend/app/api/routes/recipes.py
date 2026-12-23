"""REST endpoints for recipe history, preset demos, and manifest retrieval."""

from fastapi import APIRouter, HTTPException

from app.schemas.recipe import RecipeManifest, RecipeSummary
from app.storage.repository import RecipeRepository

router = APIRouter()
repository = RecipeRepository()


@router.get("", response_model=list[RecipeSummary])
async def list_recipes() -> list[RecipeSummary]:
    """Return preset demo recipes and locally persisted user-generated recipes."""
    return await repository.list_summaries()


@router.get("/{recipe_id}", response_model=RecipeManifest)
async def get_recipe_manifest(recipe_id: str) -> RecipeManifest:
    """Load the full persisted manifest and step timelines for a recipe."""
    manifest = await repository.load_manifest(recipe_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail=f"Recipe '{recipe_id}' not found")
    return manifest
