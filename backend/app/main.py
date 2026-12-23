"""FastAPI application entry point for Master Chef AI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import generate, recipes
from app.config import settings
from app.storage.database import init_database


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure local storage directories and SQLite index exist on startup."""
    settings.recipes_dir.mkdir(parents=True, exist_ok=True)
    settings.presets_dir.mkdir(parents=True, exist_ok=True)
    settings.sandbox_tmp_dir.mkdir(parents=True, exist_ok=True)
    await init_database(settings.sqlite_db_path)
    yield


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
    app.mount(
        "/static/recipes",
        StaticFiles(directory=str(settings.recipes_dir)),
        name="recipe_assets",
    )

    app.include_router(generate.router, prefix="/api/v1/recipes", tags=["generation"])
    app.include_router(recipes.router, prefix="/api/v1/recipes", tags=["recipes"])

    @app.get("/healthz", tags=["system"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
