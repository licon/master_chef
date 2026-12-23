"""LangGraph topology wiring: Planner -> AssetDesigner -> Parallel StepGenerator -> Finalizer."""

from typing import Any

from langgraph.constants import Send
from langgraph.graph import END, START, StateGraph

from app.agent.nodes.asset_designer import design_visual_assets_node
from app.agent.nodes.finalizer import finalize_recipe_node
from app.agent.nodes.planner import plan_recipe_node
from app.agent.nodes.step_generator import generate_step_asset_node
from app.agent.state import RecipeGraphState, StepGenerationWorkerState


def fan_out_steps(state: RecipeGraphState) -> list[Send]:
    """Dispatch each planned recipe step in parallel using LangGraph `Send`."""
    outline = state.get("outline")
    visual_spec = state.get("visual_spec")
    if outline is None or visual_spec is None:
        return []

    return [
        Send(
            "step_generator",
            StepGenerationWorkerState(
                recipe_id=state["recipe_id"],
                recipe_title=outline.title,
                step_spec=step,
                visual_spec=visual_spec,
            ),
        )
        for step in outline.steps
    ]


def build_recipe_graph() -> Any:
    """Construct and compile the Master Chef LangGraph state machine."""
    builder = StateGraph(RecipeGraphState)

    builder.add_node("recipe_planner", plan_recipe_node)
    builder.add_node("asset_designer", design_visual_assets_node)
    builder.add_node("step_generator", generate_step_asset_node)
    builder.add_node("finalizer", finalize_recipe_node)

    builder.add_edge(START, "recipe_planner")
    builder.add_edge("recipe_planner", "asset_designer")
    builder.add_conditional_edges("asset_designer", fan_out_steps, ["step_generator"])
    builder.add_edge("step_generator", "finalizer")
    builder.add_edge("finalizer", END)

    return builder.compile()
