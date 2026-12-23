"""Local restricted subprocess sandbox with resource limits, RSS watchdog, and sys.addaudithook."""

import asyncio
import os
import signal
import sys
import time
from contextlib import suppress
from pathlib import Path

from app.config import settings
from app.sandbox.ast_guard import ASTSecurityViolationError, audit_python_code
from app.sandbox.base import SandboxExecutionResult, SandboxRunner
from app.sandbox.validator import ArtifactValidationError, validate_step_artifacts

_MEMORY_EXCEEDED_EXIT_CODE = 137
_MEMORY_EXCEEDED_TAG = "SANDBOX_MEMORY_LIMIT_EXCEEDED"

_BOOTSTRAP_RUNNER_CODE = r"""
import os
import resource
import sys
import threading
import time

sys.dont_write_bytecode = True

work_dir_real = os.path.realpath(sys.argv[1])
script_name = sys.argv[2]
cpu_limit_sec = int(sys.argv[3])
max_mem_mb = int(sys.argv[4])
max_fsize_mb = int(sys.argv[5])

_MEM_EXIT_CODE = 137
_MEM_TAG = "SANDBOX_MEMORY_LIMIT_EXCEEDED"
_IS_DARWIN = sys.platform == "darwin"


def _current_peak_rss_mb() -> float:
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Darwin reports ru_maxrss in bytes; Linux/BSD report in kilobytes
    if _IS_DARWIN:
        return raw / (1024.0 * 1024.0)
    return raw / 1024.0


def _enforce_rss_cap() -> None:
    rss_mb = _current_peak_rss_mb()
    if rss_mb > max_mem_mb:
        msg = f"{_MEM_TAG}: Peak RSS {rss_mb:.1f}MB exceeded {max_mem_mb}MB limit\n"
        try:
            os.write(2, msg.encode("utf-8"))
        except OSError:
            pass
        os._exit(_MEM_EXIT_CODE)


def _start_rss_watchdog() -> None:
    def _loop() -> None:
        while True:
            _enforce_rss_cap()
            time.sleep(0.04)

    t = threading.Thread(target=_loop, name="sandbox_rss_watchdog", daemon=True)
    t.start()


# 1. Apply POSIX resource limits + cross-platform RSS watchdog thread
try:
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit_sec, cpu_limit_sec + 1))
except (ValueError, OSError):
    pass

fsize_bytes = max_fsize_mb * 1024 * 1024
try:
    resource.setrlimit(resource.RLIMIT_FSIZE, (fsize_bytes, fsize_bytes))
except (ValueError, OSError):
    pass

if sys.platform.startswith("linux") and hasattr(resource, "RLIMIT_AS"):
    mem_bytes = max_mem_mb * 1024 * 1024
    try:
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
    except (ValueError, OSError):
        pass

_start_rss_watchdog()

# 2. Restrict sys.path to Python stdlib & virtualenv prefixes only (exclude project workspace)
allowed_roots = tuple(
    os.path.realpath(p)
    for p in {sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix}
    if p
)
sys.path[:] = [
    p for p in sys.path
    if p and any(
        os.path.realpath(p) == root or os.path.realpath(p).startswith(root + os.sep)
        for root in allowed_roots
    )
]

script_full_path = os.path.join(work_dir_real, script_name)
with open(script_full_path, "r", encoding="utf-8") as _f:
    _script_source = _f.read()
_compiled_code = compile(_script_source, "generate_step.py", "exec")

# 3. Install unremovable CPython runtime audit hook before user code executes
_BLOCKED_EVENT_PREFIXES = (
    "socket.",
    "subprocess.",
    "os.system",
    "os.fork",
    "os.posix_spawn",
    "os.exec",
    "os.spawn",
    "os.kill",
    "os.remove",
    "os.unlink",
    "os.rmdir",
    "os.rename",
    "os.replace",
    "os.chmod",
    "os.chown",
    "os.symlink",
    "os.link",
    "ctypes.dlopen",
    "urllib.Request",
    "http.client.",
    "ftplib.",
    "smtplib.",
    "telnetlib.",
    "webbrowser.",
)

_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND


def _is_within(path_real: str, root_real: str) -> bool:
    return path_real == root_real or path_real.startswith(root_real + os.sep)


def _is_allowed_read_path(resolved: str) -> bool:
    return _is_within(resolved, work_dir_real) or any(
        _is_within(resolved, root) for root in allowed_roots
    )


def _sandbox_audit_hook(event: str, args: tuple) -> None:
    if event.startswith(_BLOCKED_EVENT_PREFIXES):
        raise PermissionError(f"Sandbox blocked restricted runtime operation: '{event}'")
    if event in ("os.listdir", "os.scandir"):
        raw_dir = args[0] if args and args[0] is not None else work_dir_real
        if isinstance(raw_dir, int):
            raise PermissionError("Sandbox blocked fd directory listing")
        resolved_dir = os.path.realpath(os.fspath(raw_dir))
        if not _is_allowed_read_path(resolved_dir):
            raise PermissionError(
                f"Sandbox denied directory listing outside working directory: '{raw_dir}'"
            )
        return
    if event == "open":
        raw_path = args[0] if len(args) > 0 else None
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else 0
        if isinstance(raw_path, int) or raw_path is None:
            return
        resolved = os.path.realpath(os.fspath(raw_path))
        is_write = bool(mode and any(ch in str(mode) for ch in ("w", "a", "x", "+"))) or bool(
            isinstance(flags, int) and (flags & _WRITE_FLAGS)
        )
        if is_write:
            if not _is_within(resolved, work_dir_real):
                raise PermissionError(
                    f"Sandbox denied file write outside working directory: '{raw_path}'"
                )
        else:
            if not _is_allowed_read_path(resolved):
                raise PermissionError(
                    f"Sandbox denied file read outside working directory: '{raw_path}'"
                )


sys.addaudithook(_sandbox_audit_hook)

_user_globals = {"__name__": "__main__", "__file__": "generate_step.py"}
exec(_compiled_code, _user_globals)
_enforce_rss_cap()
"""


async def _sample_pid_rss_mb(pid: int) -> float | None:
    """Best-effort parent-side RSS probe (supports Linux /proc and macOS/POSIX `ps`)."""
    statm_path = Path(f"/proc/{pid}/statm")
    if statm_path.exists():
        with suppress(OSError, ValueError):
            fields = statm_path.read_text(encoding="utf-8").split()
            if len(fields) >= 2:
                resident_pages = int(fields[1])
                page_size = os.sysconf("SC_PAGE_SIZE")
                return (resident_pages * page_size) / (1024.0 * 1024.0)

    if sys.platform == "darwin":
        ps_bin = "/bin/ps"
        if os.path.exists(ps_bin):
            with suppress(OSError, ValueError, TimeoutError):
                ps_proc = await asyncio.create_subprocess_exec(
                    ps_bin,
                    "-o",
                    "rss=",
                    "-p",
                    str(pid),
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                out, _ = await asyncio.wait_for(ps_proc.communicate(), timeout=0.4)
                if ps_proc.returncode == 0 and out.strip():
                    rss_kb = int(out.strip().splitlines()[0])
                    return rss_kb / 1024.0
    return None


class LocalSubprocessSandboxRunner(SandboxRunner):
    """Runs AST-audited Python scripts in an isolated temporary directory with strict quotas."""

    def __init__(
        self,
        *,
        base_tmp_dir: Path | None = None,
        timeout_sec: int | None = None,
        max_memory_mb: int | None = None,
        max_file_size_mb: int | None = None,
    ) -> None:
        self._base_tmp_dir = base_tmp_dir or settings.sandbox_tmp_dir
        self._timeout_sec = timeout_sec or settings.sandbox_timeout_sec
        self._max_memory_mb = max_memory_mb or settings.sandbox_max_memory_mb
        self._max_file_size_mb = max_file_size_mb or settings.sandbox_max_file_size_mb

    async def execute_step_script(
        self,
        *,
        recipe_id: str,
        step_index: int,
        attempt: int,
        python_code: str,
        required_layer_ids: set[str] | None = None,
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

        work_dir = (
            self._base_tmp_dir / recipe_id / f"step_{step_index:02d}_attempt_{attempt}"
        ).resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
        # Use a non-.py filename on disk so `uvicorn --reload` (WatchFiles PythonFilter)
        # never mistakes transient sandbox scripts under `data/sandbox_tmp` for app code changes.
        script_path = work_dir / "generate_step.code"
        script_path.write_text(python_code, encoding="utf-8")

        sanitized_env = {
            "PATH": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONIOENCODING": "utf-8",
            "LC_ALL": "C.UTF-8",
        }

        cpu_limit_sec = max(2, int(self._timeout_sec) + 1)

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-B",
            "-c",
            _BOOTSTRAP_RUNNER_CODE,
            str(work_dir),
            script_path.name,
            str(cpu_limit_sec),
            str(self._max_memory_mb),
            str(self._max_file_size_mb),
            cwd=str(work_dir),
            env=sanitized_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )

        killed_for_memory = False
        observed_rss_mb = 0.0

        async def _parent_rss_monitor() -> None:
            nonlocal killed_for_memory, observed_rss_mb
            if proc.pid is None:
                return
            while proc.returncode is None:
                await asyncio.sleep(0.12)
                if proc.returncode is not None:
                    break
                rss_mb = await _sample_pid_rss_mb(proc.pid)
                if rss_mb is not None and rss_mb > self._max_memory_mb:
                    killed_for_memory = True
                    observed_rss_mb = rss_mb
                    self._terminate_process_group(proc)
                    break

        monitor_task = asyncio.create_task(_parent_rss_monitor())
        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=self._timeout_sec,
            )
        except TimeoutError:
            self._terminate_process_group(proc)
            await proc.wait()
            return SandboxExecutionResult(
                success=False,
                stderr=f"Sandbox execution timed out after {self._timeout_sec}s",
                error_stage="timeout",
                execution_ms=int((time.perf_counter() - started) * 1000),
            )
        finally:
            if not monitor_task.done():
                monitor_task.cancel()
                with suppress(asyncio.CancelledError):
                    await monitor_task

        stdout_text = stdout_bytes.decode("utf-8", errors="replace")
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        if (
            killed_for_memory
            or proc.returncode == _MEMORY_EXCEEDED_EXIT_CODE
            or _MEMORY_EXCEEDED_TAG in stderr_text
            or "MemoryError" in stderr_text
        ):
            detail = (
                stderr_text.strip()
                or f"Sandbox process exceeded memory limit ({observed_rss_mb:.1f}MB > "
                f"{self._max_memory_mb}MB)"
            )
            return SandboxExecutionResult(
                success=False,
                stdout=stdout_text,
                stderr=detail,
                error_stage="memory_limit_exceeded",
                execution_ms=elapsed_ms,
            )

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
            timeline = validate_step_artifacts(
                svg_path,
                timeline_path,
                expected_step_index=step_index,
                required_layer_ids=required_layer_ids,
            )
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
            timeline=timeline,
            stdout=stdout_text,
            stderr=stderr_text,
            execution_ms=elapsed_ms,
        )

    @staticmethod
    def _terminate_process_group(proc: asyncio.subprocess.Process) -> None:
        """Kill the isolated process group cleanly on timeout or memory violation."""
        if proc.pid is None:
            return
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            proc.kill()
