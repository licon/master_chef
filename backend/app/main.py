"""FastAPI application entry point for Master Chef AI."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from weakref import WeakKeyDictionary

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.agent.checkpointer import CheckpointerManager
from app.agent.graph import build_recipe_graph
from app.api.routes import generate, recipes
from app.config import settings
from app.logging_config import configure_app_logging
from app.storage.database import init_database
from app.storage.presets_seed import seed_builtin_presets
from app.storage.repository import RecipeRepository

_APP_INIT_LOCKS: WeakKeyDictionary[FastAPI, asyncio.Lock] = WeakKeyDictionary()


def _get_app_init_lock(app: FastAPI) -> asyncio.Lock:
    """Return a per-FastAPI-instance initialization mutex."""
    lock = _APP_INIT_LOCKS.get(app)
    if lock is None:
        lock = asyncio.Lock()
        _APP_INIT_LOCKS[app] = lock
    return lock


async def ensure_app_services(app: FastAPI) -> tuple[Any, RecipeRepository]:
    """Thread/coroutine-safe initialization of SQLite, presets, Checkpointer, and LangGraph."""
    if (
        getattr(app.state, "recipe_graph", None) is not None
        and getattr(app.state, "repository", None) is not None
    ):
        return app.state.recipe_graph, app.state.repository

    async with _get_app_init_lock(app):
        if (
            getattr(app.state, "recipe_graph", None) is not None
            and getattr(app.state, "repository", None) is not None
        ):
            return app.state.recipe_graph, app.state.repository

        settings.recipes_dir.mkdir(parents=True, exist_ok=True)
        settings.presets_dir.mkdir(parents=True, exist_ok=True)
        settings.sandbox_tmp_dir.mkdir(parents=True, exist_ok=True)
        configure_app_logging()

        await init_database(settings.sqlite_db_path)
        await seed_builtin_presets(settings.presets_dir, settings.sqlite_db_path)

        repository = getattr(app.state, "repository", None) or RecipeRepository(
            recipes_dir=settings.recipes_dir,
            presets_dir=settings.presets_dir,
            db_path=settings.sqlite_db_path,
        )
        await repository.sync_disk_to_sqlite()

        prev_ckpt: CheckpointerManager | None = getattr(app.state, "checkpointer_manager", None)
        if prev_ckpt is not None:
            await prev_ckpt.close()

        ckpt_manager = CheckpointerManager(settings.checkpoint_db_path)
        try:
            saver = await ckpt_manager.start()
            compiled_graph = build_recipe_graph(checkpointer=saver)
        except Exception:
            await ckpt_manager.close()
            raise

        app.state.repository = repository
        app.state.checkpointer_manager = ckpt_manager
        app.state.recipe_graph = compiled_graph
        return compiled_graph, repository


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite index, built-in presets, and LangGraph SQLite checkpointer on startup."""
    await ensure_app_services(app)
    try:
        yield
    finally:
        async with _get_app_init_lock(app):
            ckpt_manager: CheckpointerManager | None = getattr(
                app.state, "checkpointer_manager", None
            )
            if ckpt_manager is not None:
                await ckpt_manager.close()
                app.state.checkpointer_manager = None
                app.state.recipe_graph = None


def create_app() -> FastAPI:
    """Create and configure the FastAPI instance."""
    app = FastAPI(
        title="Master Chef AI API",
        description="One-sentence interactive SVG recipe animation agent powered by LangGraph",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    settings.recipes_dir.mkdir(parents=True, exist_ok=True)
    settings.presets_dir.mkdir(parents=True, exist_ok=True)
    configure_app_logging()

    app.mount(
        "/static/recipes",
        StaticFiles(directory=str(settings.recipes_dir)),
        name="recipe_assets",
    )
    app.mount(
        "/static/presets",
        StaticFiles(directory=str(settings.presets_dir)),
        name="preset_assets",
    )

    app.include_router(generate.router, prefix="/api/v1/recipes", tags=["generation"])
    app.include_router(recipes.router, prefix="/api/v1/recipes", tags=["recipes"])

    @app.get("/healthz", tags=["system"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
