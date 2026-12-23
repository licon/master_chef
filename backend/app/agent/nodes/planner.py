"""Node 1: RecipePlanner — transforms one-sentence prompt into structured RecipeOutline."""

from typing import Any

from app.agent.state import RecipeGraphState


async def plan_recipe_node(state: RecipeGraphState) -> dict[str, Any]:
    """Generate structured recipe outline from `state['source_prompt']`.

    Skeleton contract: LLM structured output call (`with_structured_output(RecipeOutline)`)
    will be implemented here in Milestone 3.
    """
    _ = state["source_prompt"]
    raise NotImplementedError("RecipePlanner LLM invocation is scheduled for Milestone 3")
