"""Abstract sandbox runner contract allowing seamless swap between local subprocess and Docker."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from app.schemas.timeline import StepTimeline


@dataclass(slots=True)
class SandboxExecutionResult:
    """Outcome of running LLM-generated Python drawing script inside a sandbox."""

    success: bool
    svg_path: Path | None = None
    timeline_path: Path | None = None
    timeline: StepTimeline | None = None
    stdout: str = ""
    stderr: str = ""
    error_stage: str | None = None
    execution_ms: int = 0


class SandboxRunner(ABC):
    """Unified interface for executing untrusted Python SVG generation scripts."""

    @abstractmethod
    async def execute_step_script(
        self,
        *,
        recipe_id: str,
        step_index: int,
        attempt: int,
        python_code: str,
        required_layer_ids: set[str] | None = None,
    ) -> SandboxExecutionResult:
        """Audit, execute, and validate outputs (`scene.svg` + `timeline.json`) for one step."""
