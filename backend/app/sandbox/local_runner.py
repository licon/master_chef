"""Local restricted subprocess sandbox implementation."""

import asyncio
import sys
import time
from pathlib import Path

from app.config import settings
from app.sandbox.ast_guard import ASTSecurityViolationError, audit_python_code
from app.sandbox.base import SandboxExecutionResult, SandboxRunner
from app.sandbox.validator import ArtifactValidationError, validate_step_artifacts


class LocalSubprocessSandboxRunner(SandboxRunner):
    """Runs AST-audited Python scripts in an isolated temporary directory with strict timeouts."""

    def __init__(
        self,
        *,
        base_tmp_dir: Path | None = None,
        timeout_sec: int | None = None,
    ) -> None:
        self._base_tmp_dir = base_tmp_dir or settings.sandbox_tmp_dir
        self._timeout_sec = timeout_sec or settings.sandbox_timeout_sec

    async def execute_step_script(
        self,
        *,
        recipe_id: str,
        step_index: int,
        attempt: int,
        python_code: str,
    ) -> SandboxExecutionResult:
        """Audit Python source, run in sanitized child process, and validate SVG + Timeline."""
        started = time.perf_counter()

        try:
            audit_python_code(python_code)
        except ASTSecurityViolationError as exc:
            return SandboxExecutionResult(
                success=False,
                stderr=str(exc),
                error_stage="ast_guard",
                execution_ms=int((time.perf_counter() - started) * 1000),
            )

        work_dir = self._base_tmp_dir / recipe_id / f"step_{step_index:02d}_attempt_{attempt}"
        work_dir.mkdir(parents=True, exist_ok=True)
        script_path = work_dir / "generate_step.py"
        script_path.write_text(python_code, encoding="utf-8")

        sanitized_env = {
            "PATH": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
        }

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            script_path.name,
            cwd=str(work_dir),
            env=sanitized_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=self._timeout_sec,
            )
        except TimeoutError:
            proc.kill()
            await proc.wait()
            return SandboxExecutionResult(
                success=False,
                stderr=f"Sandbox execution timed out after {self._timeout_sec}s",
                error_stage="timeout",
                execution_ms=int((time.perf_counter() - started) * 1000),
            )

        stdout_text = stdout_bytes.decode("utf-8", errors="replace")
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        if proc.returncode != 0:
            return SandboxExecutionResult(
                success=False,
                stdout=stdout_text,
                stderr=stderr_text,
                error_stage="runtime_error",
                execution_ms=elapsed_ms,
            )

        svg_path = work_dir / "scene.svg"
        timeline_path = work_dir / "timeline.json"
        try:
            validate_step_artifacts(svg_path, timeline_path)
        except (ArtifactValidationError, ValueError) as exc:
            return SandboxExecutionResult(
                success=False,
                stdout=stdout_text,
                stderr=str(exc),
                error_stage="artifact_validation",
                execution_ms=elapsed_ms,
            )

        return SandboxExecutionResult(
            success=True,
            svg_path=svg_path,
            timeline_path=timeline_path,
            stdout=stdout_text,
            stderr=stderr_text,
            execution_ms=elapsed_ms,
        )
