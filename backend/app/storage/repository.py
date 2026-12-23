"""Filesystem + SQLite repository for reading and saving generated recipe bundles."""

from pathlib import Path

from app.config import settings
from app.schemas.recipe import RecipeManifest, RecipeSummary


class RecipeRepository:
    """Manages `data/recipes/<recipe_id>/manifest.json` bundles and preset demos."""

    def __init__(self, recipes_dir: Path | None = None, presets_dir: Path | None = None) -> None:
        self._recipes_dir = recipes_dir or settings.recipes_dir
        self._presets_dir = presets_dir or settings.presets_dir

    async def list_summaries(self) -> list[RecipeSummary]:
        """List preset demo recipes followed by locally persisted generated recipes."""
        summaries: list[RecipeSummary] = []
        for base_dir in (self._presets_dir, self._recipes_dir):
            if not base_dir.exists():
                continue
            for manifest_file in sorted(base_dir.glob("*/manifest.json"), reverse=True):
                manifest = RecipeManifest.model_validate_json(
                    manifest_file.read_text(encoding="utf-8")
                )
                summaries.append(
                    RecipeSummary(
                        recipeId=manifest.recipe_id,
                        title=manifest.outline.title,
                        subtitle=manifest.outline.subtitle,
                        stepCount=len(manifest.outline.steps),
                        status=manifest.status,
                        isPreset=manifest.is_preset,
                        createdAt=manifest.created_at,
                    )
                )
        return summaries

    async def load_manifest(self, recipe_id: str) -> RecipeManifest | None:
        """Load a recipe manifest by ID from presets or generated recipes directory."""
        for base_dir in (self._presets_dir, self._recipes_dir):
            candidate = base_dir / recipe_id / "manifest.json"
            if candidate.exists():
                return RecipeManifest.model_validate_json(candidate.read_text(encoding="utf-8"))
        return None

    async def save_manifest(self, manifest: RecipeManifest) -> Path:
        """Persist `manifest.json` inside `data/recipes/<recipe_id>/`."""
        target_dir = self._recipes_dir / manifest.recipe_id
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = target_dir / "manifest.json"
        manifest_path.write_text(
            manifest.model_dump_json(by_alias=True, indent=2),
            encoding="utf-8",
        )
        return manifest_path
