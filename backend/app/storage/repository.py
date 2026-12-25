"""Filesystem + SQLite repository for reading and atomically saving generated recipe bundles."""

import asyncio
import os
import re
from pathlib import Path
from typing import Literal

from app.config import settings
from app.sandbox.validator import sanitize_svg_file
from app.schemas.recipe import (
    GenerationMetrics,
    RecipeManifest,
    RecipeSummary,
    StepAssetBundle,
    VisualSpec,
)
from app.storage.database import query_recipe_summaries, upsert_recipe_index

RECIPE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{3,64}$")

_RECIPE_LOCKS: dict[str, asyncio.Lock] = {}


class InvalidRecipeIdError(ValueError):
    """Raised when a recipe_id fails identifier validation (e.g. path traversal attempt)."""


def validate_recipe_id(recipe_id: str) -> str:
    """Ensure `recipe_id` is a clean alphanumeric identifier safe for filesystem paths."""
    if not RECIPE_ID_PATTERN.fullmatch(recipe_id):
        raise InvalidRecipeIdError(f"Invalid recipe identifier: '{recipe_id}'")
    return recipe_id


def _get_recipe_lock(recipe_id: str) -> asyncio.Lock:
    """Return a per-recipe asyncio.Lock protecting concurrent manifest read-modify-writes."""
    lock = _RECIPE_LOCKS.get(recipe_id)
    if lock is None:
        lock = asyncio.Lock()
        _RECIPE_LOCKS[recipe_id] = lock
    return lock


class RecipeRepository:
    """Manages `data/recipes/<recipe_id>/manifest.json` bundles, preset demos, and SQLite index."""

    def __init__(
        self,
        recipes_dir: Path | None = None,
        presets_dir: Path | None = None,
        db_path: Path | None = None,
    ) -> None:
        self._recipes_dir = recipes_dir or settings.recipes_dir
        self._presets_dir = presets_dir or settings.presets_dir
        self._db_path = db_path or settings.sqlite_db_path

    @property
    def db_path(self) -> Path:
        """Return the SQLite database path backing this repository."""
        return self._db_path

    async def list_summaries(self, owner_id: str | None = None) -> list[RecipeSummary]:
        """List preset demo recipes followed by generated recipes belonging to `owner_id`."""
        if self._db_path.exists():
            return await query_recipe_summaries(self._db_path, owner_id=owner_id)
        return self._scan_disk_summaries(owner_id=owner_id)

    def _scan_disk_summaries(self, owner_id: str | None = None) -> list[RecipeSummary]:
        """Fallback filesystem scan when SQLite index has not been created yet."""
        summaries: list[RecipeSummary] = []
        for base_dir in (self._presets_dir, self._recipes_dir):
            if not base_dir.exists():
                continue
            for manifest_file in sorted(base_dir.glob("*/manifest.json"), reverse=True):
                manifest = RecipeManifest.model_validate_json(
                    manifest_file.read_text(encoding="utf-8")
                )
                is_visible = manifest.is_preset or (
                    owner_id is not None
                    and manifest.owner_id is not None
                    and manifest.owner_id == owner_id
                )
                if not is_visible:
                    continue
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

    async def sync_disk_to_sqlite(self) -> int:
        """Scan preset and generated manifest files on disk and ensure all are indexed in SQLite."""
        count = 0
        for base_dir in (self._presets_dir, self._recipes_dir):
            if not base_dir.exists():
                continue
            for manifest_file in sorted(base_dir.glob("*/manifest.json")):
                manifest = RecipeManifest.model_validate_json(
                    manifest_file.read_text(encoding="utf-8")
                )
                await upsert_recipe_index(self._db_path, manifest, manifest_file)
                count += 1
        return count

    async def load_manifest(self, recipe_id: str) -> RecipeManifest | None:
        """Load a recipe manifest by ID from presets or generated recipes directory."""
        validate_recipe_id(recipe_id)
        for base_dir in (self._presets_dir, self._recipes_dir):
            candidate = base_dir / recipe_id / "manifest.json"
            if candidate.exists():
                return RecipeManifest.model_validate_json(candidate.read_text(encoding="utf-8"))
        return None

    async def save_manifest(self, manifest: RecipeManifest) -> Path:
        """Atomically persist `manifest.json` and update SQLite metadata index."""
        validate_recipe_id(manifest.recipe_id)
        async with _get_recipe_lock(manifest.recipe_id):
            return await self._write_manifest_unlocked(manifest)

    async def _write_manifest_unlocked(
        self,
        manifest: RecipeManifest,
        *,
        sync_index: bool = True,
    ) -> Path:
        base_dir = self._presets_dir if manifest.is_preset else self._recipes_dir
        target_dir = base_dir / manifest.recipe_id
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = target_dir / "manifest.json"
        tmp_path = target_dir / ".manifest.json.tmp"
        tmp_path.write_text(
            manifest.model_dump_json(by_alias=True, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp_path, manifest_path)
        if sync_index:
            await upsert_recipe_index(self._db_path, manifest, manifest_path)
        return manifest_path

    def persist_step_svg(
        self,
        recipe_id: str,
        step_index: int,
        source_svg_path: Path,
        *,
        is_preset: bool = False,
    ) -> str:
        """Sanitize and copy `scene.svg` into permanent recipe storage and return its public URL."""
        validate_recipe_id(recipe_id)
        base_dir = self._presets_dir if is_preset else self._recipes_dir
        url_prefix = "/static/presets" if is_preset else "/static/recipes"
        filename = f"step_{step_index:02d}.svg"
        target_svg_path = base_dir / recipe_id / filename
        sanitize_svg_file(source_svg_path, target_svg_path)
        return f"{url_prefix}/{recipe_id}/{filename}"

    async def update_visual_spec(
        self,
        recipe_id: str,
        visual_spec: VisualSpec,
        metrics: GenerationMetrics | None = None,
    ) -> RecipeManifest | None:
        """Atomically attach `visual_spec` to an existing recipe manifest."""
        validate_recipe_id(recipe_id)
        async with _get_recipe_lock(recipe_id):
            manifest = await self.load_manifest(recipe_id)
            if manifest is None:
                return None
            manifest.visual_spec = visual_spec
            if metrics is not None:
                manifest.metrics = metrics
            await self._write_manifest_unlocked(manifest)
            return manifest

    async def register_step_asset(
        self,
        recipe_id: str,
        step_bundle: StepAssetBundle,
        metrics: GenerationMetrics | None = None,
    ) -> RecipeManifest | None:
        """Atomically insert or update a single ready step bundle in `manifest.json`."""
        validate_recipe_id(recipe_id)
        async with _get_recipe_lock(recipe_id):
            manifest = await self.load_manifest(recipe_id)
            if manifest is None:
                return None
            manifest.step_assets[step_bundle.step_index] = step_bundle
            if metrics is not None:
                manifest.metrics = metrics
            await self._write_manifest_unlocked(manifest)
            return manifest

    async def update_metrics(
        self,
        recipe_id: str,
        metrics: GenerationMetrics,
    ) -> RecipeManifest | None:
        """Atomically persist monotonic elapsed duration & token usage into `manifest.json`."""
        validate_recipe_id(recipe_id)
        async with _get_recipe_lock(recipe_id):
            manifest = await self.load_manifest(recipe_id)
            if manifest is None:
                return None
            prev = manifest.metrics
            if prev is not None and (
                prev.llm_calls > metrics.llm_calls
                or (
                    prev.llm_calls == metrics.llm_calls and prev.total_tokens > metrics.total_tokens
                )
            ):
                prev.elapsed_ms = max(prev.elapsed_ms, metrics.elapsed_ms)
            else:
                manifest.metrics = metrics
            await self._write_manifest_unlocked(manifest, sync_index=False)
            return manifest

    async def finalize_manifest(
        self,
        recipe_id: str,
        status: Literal["generating", "completed", "partial_completed", "failed"],
        completed_steps: list[StepAssetBundle] | None = None,
        metrics: GenerationMetrics | None = None,
    ) -> RecipeManifest | None:
        """Atomically merge final steps and update build status in `manifest.json` and SQLite."""
        validate_recipe_id(recipe_id)
        async with _get_recipe_lock(recipe_id):
            manifest = await self.load_manifest(recipe_id)
            if manifest is None:
                return None
            if completed_steps:
                for bundle in completed_steps:
                    manifest.step_assets[bundle.step_index] = bundle
            manifest.status = status
            if metrics is not None:
                manifest.metrics = metrics
            await self._write_manifest_unlocked(manifest)
            return manifest
