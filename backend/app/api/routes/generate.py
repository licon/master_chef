"""SSE endpoint for progressive LangGraph recipe animation generation."""

from collections.abc import AsyncIterator

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse

from app.schemas.events import GenerateRecipeRequest, SSEEnvelope

router = APIRouter()


async def _stream_recipe_generation(prompt: str) -> AsyncIterator[dict[str, str]]:
    """Stream LangGraph node progress and validated step assets over SSE.

    Note: Full LangGraph compiled graph invocation will be wired in Milestone 3.
    """
    initial_event = SSEEnvelope(
        event="session_created",
        recipeId="rcp_stub_preview",
        payload={"prompt": prompt, "message": "Generation pipeline stub initialized"},
    )
    yield {
        "event": initial_event.event,
        "data": initial_event.model_dump_json(by_alias=True),
    }


@router.post("/generate")
async def generate_recipe_stream(request: GenerateRecipeRequest) -> EventSourceResponse:
    """Accept a one-sentence cooking prompt and return an SSE stream of events."""
    return EventSourceResponse(_stream_recipe_generation(request.prompt))
