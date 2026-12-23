"""LangGraph wiring: Planner -> AssetDesigner -> Parallel StepSubgraph -> Finalizer."""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agent.nodes.asset_designer import design_visual_assets_node
from app.agent.nodes.finalizer import finalize_recipe_node
from app.agent.nodes.planner import plan_recipe_node
from app.agent.nodes.step_generator import build_step_worker_subgraph
from app.agent.state import RecipeGraphState, StepWorkerState


def fan_out_steps(state: RecipeGraphState) -> list[Send] | str:
    """Dispatch planned recipe steps in parallel using LangGraph `Send`."""
    outline = state.get("outline")
    visual_spec = state.get("visual_spec")
    if outline is None or visual_spec is None:
        return "finalizer"

    target_indices = set(state.get("target_step_indices") or [])
    steps_to_dispatch = [
        step for step in outline.steps if not target_indices or step.step_index in target_indices
    ]
    if not steps_to_dispatch:
        return "finalizer"

    force_regen = bool(target_indices)
    return [
        Send(
            "step_generator",
            StepWorkerState(
                worker_recipe_id=state["recipe_id"],
                worker_recipe_title=outline.title,
                worker_step_spec=step,
                worker_visual_spec=visual_spec,
                force_regenerate=force_regen,
            ),
        )
        for step in steps_to_dispatch
    ]


def build_recipe_graph(
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> Any:
    """Construct and compile the Master Chef LangGraph state machine with optional checkpointer."""
    builder = StateGraph(RecipeGraphState)
    step_subgraph = build_step_worker_subgraph()

    builder.add_node("recipe_planner", plan_recipe_node)
    builder.add_node("asset_designer", design_visual_assets_node)
    builder.add_node("step_generator", step_subgraph)
    builder.add_node("finalizer", finalize_recipe_node)

    builder.add_edge(START, "recipe_planner")
    builder.add_edge("recipe_planner", "asset_designer")
    builder.add_conditional_edges(
        "asset_designer",
        fan_out_steps,
        ["step_generator", "finalizer"],
    )
    builder.add_edge("step_generator", "finalizer")
    builder.add_edge("finalizer", END)

    return builder.compile(checkpointer=checkpointer)
