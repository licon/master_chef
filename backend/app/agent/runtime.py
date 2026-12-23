"""In-process runtime context, ContextVar isolation, and Step-1-priority concurrency limiter."""

import asyncio
import heapq
import itertools
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar, Token
from typing import Any, TypeVar

from pydantic import BaseModel

from app.agent.llm import (
    get_coder_llm,
    get_planner_llm,
    invoke_coder_llm,
    invoke_structured_llm,
)
from app.config import settings
from app.sandbox.base import SandboxRunner
from app.sandbox.local_runner import LocalSubprocessSandboxRunner
from app.schemas.events import SSEEnvelope, SSEEventType
from app.storage.repository import RecipeRepository

TSchema = TypeVar("TSchema", bound=BaseModel)
StructuredInvoker = Callable[[type[Any], str, str], Awaitable[Any]]
CoderInvoker = Callable[[str, str], Awaitable[str]]


class DuplicateRecipeStreamError(RuntimeError):
    """Raised when attempting to start a second concurrent stream for an active `recipe_id`."""


class PriorityStepLimiter:
    """Deadlock-free action-level concurrency limiter prioritizing Step 1 for fast TTFI."""

    def __init__(self, max_concurrency: int) -> None:
        self._max = max(1, max_concurrency)
        self._active = 0
        self._counter = itertools.count()
        self._waiters: list[list[Any]] = []

    @asynccontextmanager
    async def slot(self, step_index: int = 1) -> AsyncIterator[None]:
        """Acquire a concurrency slot with priority `0` for Step 1, `step_index` otherwise."""
        priority = 0 if step_index <= 1 else step_index
        if self._active < self._max and not self._waiters:
            self._active += 1
        else:
            event = asyncio.Event()
            entry: list[Any] = [priority, next(self._counter), event, False]
            heapq.heappush(self._waiters, entry)
            try:
                await event.wait()
            except asyncio.CancelledError:
                entry[3] = True
                if event.is_set():
                    self._release_one()
                raise

        try:
            yield
        finally:
            self._release_one()

    def _release_one(self) -> None:
        while self._waiters:
            _, _, next_event, cancelled = heapq.heappop(self._waiters)
            if not cancelled:
                next_event.set()
                return
        self._active = max(0, self._active - 1)


async def _default_structured_invoker(
    schema_cls: type[TSchema],
    system_prompt: str,
    user_prompt: str,
) -> TSchema:
    llm = get_planner_llm()
    return await invoke_structured_llm(llm, schema_cls, system_prompt, user_prompt)


async def _default_coder_invoker(system_prompt: str, user_prompt: str) -> str:
    llm = get_coder_llm()
    return await invoke_coder_llm(llm, system_prompt, user_prompt)


class AgentRuntime:
    """Holds non-serializable queues, sandbox, repository, and LLM invokers for one recipe run."""

    def __init__(
        self,
        *,
        recipe_id: str,
        event_queue: asyncio.Queue[SSEEnvelope | None] | None = None,
        repository: RecipeRepository | None = None,
        sandbox_runner: SandboxRunner | None = None,
        max_concurrency: int | None = None,
        max_retries: int | None = None,
        structured_invoker: StructuredInvoker | None = None,
        coder_invoker: CoderInvoker | None = None,
    ) -> None:
        self.recipe_id = recipe_id
        self.event_queue = event_queue
        self.repository = repository or RecipeRepository()
        self.sandbox_runner = sandbox_runner or LocalSubprocessSandboxRunner()
        self.limiter = PriorityStepLimiter(
            max_concurrency if max_concurrency is not None else settings.sandbox_max_concurrency
        )
        self.max_retries = max_retries if max_retries is not None else settings.sandbox_max_retries
        self._structured_invoker = structured_invoker or _default_structured_invoker
        self._coder_invoker = coder_invoker or _default_coder_invoker

    async def emit(self, event: SSEEventType, payload: dict[str, Any]) -> None:
        """Push a real-time SSE envelope onto the active stream queue if attached."""
        if self.event_queue is None:
            return
        envelope = SSEEnvelope(
            event=event,
            recipeId=self.recipe_id,
            payload=payload,
        )
        await self.event_queue.put(envelope)

    async def invoke_structured(
        self,
        schema_cls: type[TSchema],
        system_prompt: str,
        user_prompt: str,
    ) -> TSchema:
        """Invoke the configured structured planner model and validate against `schema_cls`."""
        result = await self._structured_invoker(schema_cls, system_prompt, user_prompt)
        if isinstance(result, schema_cls):
            return result
        return schema_cls.model_validate(result)

    async def invoke_coder(self, system_prompt: str, user_prompt: str) -> str:
        """Invoke the configured coder model and return extracted Python source code."""
        return await self._coder_invoker(system_prompt, user_prompt)


_CURRENT_RUNTIME: ContextVar[AgentRuntime | None] = ContextVar(
    "master_chef_current_runtime",
    default=None,
)
_ACTIVE_RUNTIMES: dict[str, AgentRuntime] = {}


def bind_current_runtime(runtime: AgentRuntime) -> Token[AgentRuntime | None]:
    """Bind `runtime` to the current asyncio execution context (inherited by child tasks)."""
    return _CURRENT_RUNTIME.set(runtime)


def reset_current_runtime(token: Token[AgentRuntime | None]) -> None:
    """Restore previous ContextVar state."""
    _CURRENT_RUNTIME.reset(token)


def register_runtime(runtime: AgentRuntime) -> None:
    """exclusively reserve `runtime.recipe_id`, rejecting concurrent duplicate streams."""
    if runtime.recipe_id in _ACTIVE_RUNTIMES:
        raise DuplicateRecipeStreamError(
            f"Recipe '{runtime.recipe_id}' already has an active generation or resume stream"
        )
    _ACTIVE_RUNTIMES[runtime.recipe_id] = runtime


def unregister_runtime(recipe_id: str, expected_runtime: AgentRuntime | None = None) -> None:
    """Detach an AgentRuntime only when its object identity matches `expected_runtime`."""
    current = _ACTIVE_RUNTIMES.get(recipe_id)
    if current is None:
        return
    if expected_runtime is None or current is expected_runtime:
        _ACTIVE_RUNTIMES.pop(recipe_id, None)


def get_runtime(recipe_id: str) -> AgentRuntime:
    """Resolve AgentRuntime from task-local ContextVar first, then registry, else headless."""
    ctx_runtime = _CURRENT_RUNTIME.get()
    if ctx_runtime is not None and ctx_runtime.recipe_id == recipe_id:
        return ctx_runtime
    registered = _ACTIVE_RUNTIMES.get(recipe_id)
    if registered is not None:
        return registered
    # Return ephemeral headless runtime for offline/unit calls without polluting active registry
    return AgentRuntime(recipe_id=recipe_id)
