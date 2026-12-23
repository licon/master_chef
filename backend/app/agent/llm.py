"""OpenAI-compatible dual-model client factory, structured output adapter, and code extractor."""

import json
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Any, TypeVar

import openai
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)

TSchema = TypeVar("TSchema", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.DOTALL | re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*\n(.*?)```", flags=re.DOTALL | re.IGNORECASE)
_CJK_CHAR_RE = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")


@dataclass(frozen=True, slots=True)
class LLMTokenUsage:
    """Normalized token count record for a single LLM request."""

    input_tokens: int
    output_tokens: int
    total_tokens: int
    is_estimated: bool = False


UsageReporter = Callable[[LLMTokenUsage], Awaitable[None]]
_USAGE_REPORTER: ContextVar[UsageReporter | None] = ContextVar(
    "master_chef_llm_usage_reporter",
    default=None,
)


def bind_usage_reporter(reporter: UsageReporter) -> Token[UsageReporter | None]:
    """Bind a per-run async token usage reporter to the current asyncio context."""
    return _USAGE_REPORTER.set(reporter)


def reset_usage_reporter(token: Token[UsageReporter | None]) -> None:
    """Restore previous token usage reporter ContextVar state."""
    _USAGE_REPORTER.reset(token)


async def report_llm_token_usage(usage: LLMTokenUsage) -> None:
    """Dispatch `usage` to the active runtime's reporter if bound."""
    if usage.total_tokens <= 0 and usage.input_tokens <= 0 and usage.output_tokens <= 0:
        return
    reporter = _USAGE_REPORTER.get()
    if reporter is not None:
        await reporter(usage)


def estimate_text_tokens(text: str) -> int:
    """Zero-network offline token heuristic used only when an upstream proxy omits usage."""
    stripped = text.strip()
    if not stripped:
        return 0
    cjk_count = len(_CJK_CHAR_RE.findall(stripped))
    non_cjk_chars = max(0, len(stripped) - cjk_count)
    estimated = cjk_count + math.ceil(non_cjk_chars / 3.8)
    return max(1, estimated)


def _coerce_token_int(value: Any) -> int:
    """Safely coerce untyped usage fields to a non-negative int without raising."""
    if value is None or isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, float):
        return max(0, int(value)) if math.isfinite(value) else 0
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return 0
        try:
            return max(0, int(stripped))
        except ValueError:
            try:
                as_float = float(stripped)
            except (TypeError, ValueError, OverflowError):
                return 0
            return max(0, int(as_float)) if math.isfinite(as_float) else 0
    return 0


def _first_positive_token_int(raw_dict: dict[str, Any], *keys: str) -> int:
    for key in keys:
        coerced = _coerce_token_int(raw_dict.get(key))
        if coerced > 0:
            return coerced
    return 0


def _parse_usage_dict(raw_dict: Any) -> LLMTokenUsage | None:
    if not isinstance(raw_dict, dict):
        return None
    in_tok = _first_positive_token_int(raw_dict, "input_tokens", "prompt_tokens")
    out_tok = _first_positive_token_int(raw_dict, "output_tokens", "completion_tokens")
    tot_tok = _first_positive_token_int(raw_dict, "total_tokens")
    if in_tok <= 0 and out_tok <= 0 and tot_tok <= 0:
        return None
    tot_tok = max(tot_tok, in_tok + out_tok)
    return LLMTokenUsage(
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=tot_tok,
        is_estimated=False,
    )


def _extract_token_usage(message_or_chunk: Any) -> LLMTokenUsage | None:
    """Extract normalized token usage from LangChain AIMessage / AIMessageChunk metadata."""
    if message_or_chunk is None:
        return None

    try:
        direct_meta = getattr(message_or_chunk, "usage_metadata", None)
        if direct_meta is None and isinstance(message_or_chunk, dict):
            direct_meta = message_or_chunk.get("usage_metadata")
        parsed = _parse_usage_dict(direct_meta)
        if parsed is not None:
            return parsed

        resp_meta = getattr(message_or_chunk, "response_metadata", None)
        if isinstance(resp_meta, dict):
            for key in ("token_usage", "usage"):
                parsed = _parse_usage_dict(resp_meta.get(key))
                if parsed is not None:
                    return parsed

        extra_kwargs = getattr(message_or_chunk, "additional_kwargs", None)
        if isinstance(extra_kwargs, dict):
            parsed = _parse_usage_dict(extra_kwargs.get("usage"))
            if parsed is not None:
                return parsed
    except Exception:
        logger.debug("Ignoring malformed token usage metadata on %r", type(message_or_chunk))
        return None

    return None


class LLMConfigurationError(RuntimeError):
    """Raised when LLM_API_KEY is missing or unconfigured."""


class StructuredOutputParseError(ValueError):
    """Raised when LLM structured JSON output still fails validation after repair."""


def ensure_llm_configured() -> None:
    """Validate that an API key has been provided before making live LLM calls."""
    key = settings.llm_api_key.strip()
    if not key or key == "your_api_key_here":
        raise LLMConfigurationError(
            "LLM_API_KEY is not configured. Please set LLM_API_KEY and LLM_BASE_URL in .env"
        )


def get_planner_llm() -> ChatOpenAI:
    """Create ChatOpenAI instance configured for recipe planning and visual spec design."""
    ensure_llm_configured()
    return ChatOpenAI(
        model=settings.planner_model,
        api_key=SecretStr(settings.llm_api_key),
        base_url=settings.llm_base_url,
        timeout=settings.llm_request_timeout_sec,
        max_retries=settings.llm_max_retries,
        temperature=0.3,
        stream_usage=True,
    )


def get_coder_llm() -> ChatOpenAI:
    """Create ChatOpenAI instance configured for deterministic Python SVG code generation."""
    ensure_llm_configured()
    return ChatOpenAI(
        model=settings.coder_model,
        api_key=SecretStr(settings.llm_api_key),
        base_url=settings.llm_base_url,
        timeout=settings.llm_request_timeout_sec,
        max_retries=settings.llm_max_retries,
        temperature=0.2,
        stream_usage=True,
    )


def _message_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content)


async def _collect_llm_text(llm: Any, messages: list[BaseMessage], label: str) -> str:
    """Stream tokens via `llm.astream` when supported so long responses avoid full-body timeouts."""
    model_name = getattr(llm, "model_name", getattr(llm, "model", type(llm).__name__))
    started = time.perf_counter()
    prompt_chars_text = "\n".join(_message_to_text(m.content) for m in messages)

    if hasattr(llm, "astream"):
        chunks: list[str] = []
        chunk_count = 0
        stream_in_tok = 0
        stream_out_tok = 0
        stream_tot_tok = 0
        saw_api_usage = False

        async def _consume_stream(extra_kwargs: dict[str, Any]) -> None:
            nonlocal chunk_count, stream_in_tok, stream_out_tok, stream_tot_tok, saw_api_usage
            stream_iter = (
                llm.astream(messages, **extra_kwargs) if extra_kwargs else llm.astream(messages)
            )
            async for chunk in stream_iter:
                chunk_count += 1
                chunk_usage = _extract_token_usage(chunk)
                if chunk_usage is not None:
                    saw_api_usage = True
                    stream_in_tok = max(stream_in_tok, chunk_usage.input_tokens)
                    stream_out_tok = max(stream_out_tok, chunk_usage.output_tokens)
                    stream_tot_tok = max(
                        stream_tot_tok,
                        chunk_usage.total_tokens,
                        stream_in_tok + stream_out_tok,
                    )
                raw_piece = getattr(chunk, "content", chunk)
                text_piece = _message_to_text(raw_piece)
                if text_piece:
                    chunks.append(text_piece)

        try:
            await _consume_stream({})
        except openai.BadRequestError as bad_req:
            err_lower = str(bad_req).lower()
            if chunk_count == 0 and ("stream_options" in err_lower or "include_usage" in err_lower):
                logger.info(
                    "Upstream provider rejected stream_options on %s; "
                    "retrying with stream_usage=False",
                    model_name,
                )
                await _consume_stream({"stream_usage": False})
            else:
                elapsed_ms = int((time.perf_counter() - started) * 1000)
                partial_chars = sum(len(part) for part in chunks)
                logger.warning(
                    "LLM stream aborted "
                    "[%s | model=%s | elapsed=%dms | chunks=%d | chars=%d] %s: %s",
                    label,
                    model_name,
                    elapsed_ms,
                    chunk_count,
                    partial_chars,
                    type(bad_req).__name__,
                    bad_req,
                )
                raise
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            partial_chars = sum(len(part) for part in chunks)
            logger.warning(
                "LLM stream aborted [%s | model=%s | elapsed=%dms | chunks=%d | chars=%d] %s: %s",
                label,
                model_name,
                elapsed_ms,
                chunk_count,
                partial_chars,
                type(exc).__name__,
                exc,
            )
            raise

        full_text = "".join(chunks)
        if saw_api_usage and stream_tot_tok > 0:
            usage = LLMTokenUsage(
                input_tokens=stream_in_tok,
                output_tokens=stream_out_tok,
                total_tokens=stream_tot_tok,
                is_estimated=False,
            )
        else:
            in_est = estimate_text_tokens(prompt_chars_text)
            out_est = estimate_text_tokens(full_text)
            usage = LLMTokenUsage(
                input_tokens=in_est,
                output_tokens=out_est,
                total_tokens=in_est + out_est,
                is_estimated=True,
            )
        await report_llm_token_usage(usage)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "LLM stream completed "
            "[%s | model=%s | elapsed=%dms | chunks=%d | chars=%d | tokens=%d%s]",
            label,
            model_name,
            elapsed_ms,
            chunk_count,
            len(full_text),
            usage.total_tokens,
            "~est" if usage.is_estimated else "",
        )
        return full_text

    try:
        resp = await llm.ainvoke(messages)
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.warning(
            "LLM invoke failed [%s | model=%s | elapsed=%dms] %s: %s",
            label,
            model_name,
            elapsed_ms,
            type(exc).__name__,
            exc,
        )
        raise

    full_text = _message_to_text(getattr(resp, "content", resp))
    inv_usage = _extract_token_usage(resp)
    if inv_usage is None:
        in_est = estimate_text_tokens(prompt_chars_text)
        out_est = estimate_text_tokens(full_text)
        inv_usage = LLMTokenUsage(
            input_tokens=in_est,
            output_tokens=out_est,
            total_tokens=in_est + out_est,
            is_estimated=True,
        )
    await report_llm_token_usage(inv_usage)

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "LLM invoke completed [%s | model=%s | elapsed=%dms | chars=%d | tokens=%d%s]",
        label,
        model_name,
        elapsed_ms,
        len(full_text),
        inv_usage.total_tokens,
        "~est" if inv_usage.is_estimated else "",
    )
    return full_text


def extract_python_code(raw_text: str) -> str:
    """Extract executable Python source from Markdown code fences or raw LLM response."""
    matches = _CODE_FENCE_RE.findall(raw_text)
    if matches:
        # Pick the longest Python code block when multiple snippets are present
        return max((m.strip() for m in matches), key=len)
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return cleaned


def extract_json_payload(raw_text: str) -> str:
    """Extract a JSON object string from fenced Markdown or surrounding prose."""
    fenced = _JSON_FENCE_RE.findall(raw_text)
    if fenced:
        return fenced[0].strip()
    stripped = raw_text.strip()
    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        return stripped[first_brace : last_brace + 1]
    return stripped


async def invoke_structured_llm(
    llm: Any,
    schema_cls: type[TSchema],
    system_prompt: str,
    user_prompt: str,
) -> TSchema:
    """Invoke LLM for Pydantic `schema_cls` with automatic JSON-schema prompt fallback."""
    schema_name = schema_cls.__name__
    model_name = getattr(llm, "model_name", getattr(llm, "model", type(llm).__name__))
    messages: list[BaseMessage] = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    if hasattr(llm, "with_structured_output"):
        started = time.perf_counter()
        use_include_raw = True
        try:
            try:
                structured_runner = llm.with_structured_output(schema_cls, include_raw=True)
            except TypeError:
                use_include_raw = False
                structured_runner = llm.with_structured_output(schema_cls)

            raw_output = await structured_runner.ainvoke(messages)
            elapsed_ms = int((time.perf_counter() - started) * 1000)

            parsed: Any = raw_output
            recorded_raw_usage = False
            if use_include_raw and isinstance(raw_output, dict) and "parsed" in raw_output:
                raw_msg = raw_output.get("raw")
                raw_usage = _extract_token_usage(raw_msg)
                if raw_usage is not None:
                    await report_llm_token_usage(raw_usage)
                    recorded_raw_usage = True
                elif raw_msg is not None:
                    raw_text_piece = _message_to_text(getattr(raw_msg, "content", ""))
                    if raw_text_piece:
                        in_est = estimate_text_tokens(f"{system_prompt}\n{user_prompt}")
                        out_est = estimate_text_tokens(raw_text_piece)
                        await report_llm_token_usage(
                            LLMTokenUsage(
                                input_tokens=in_est,
                                output_tokens=out_est,
                                total_tokens=in_est + out_est,
                                is_estimated=True,
                            )
                        )
                        recorded_raw_usage = True
                if raw_output.get("parsing_error") is not None:
                    raise raw_output["parsing_error"]
                parsed = raw_output.get("parsed")

            if isinstance(parsed, schema_cls):
                if not recorded_raw_usage:
                    in_est = estimate_text_tokens(f"{system_prompt}\n{user_prompt}")
                    out_est = estimate_text_tokens(parsed.model_dump_json(by_alias=True))
                    await report_llm_token_usage(
                        LLMTokenUsage(
                            input_tokens=in_est,
                            output_tokens=out_est,
                            total_tokens=in_est + out_est,
                            is_estimated=True,
                        )
                    )
                logger.info(
                    "Structured output succeeded [schema=%s | model=%s | elapsed=%dms]",
                    schema_name,
                    model_name,
                    elapsed_ms,
                )
                return parsed
            if isinstance(parsed, dict):
                validated = schema_cls.model_validate(parsed)
                if not recorded_raw_usage:
                    in_est = estimate_text_tokens(f"{system_prompt}\n{user_prompt}")
                    out_est = estimate_text_tokens(validated.model_dump_json(by_alias=True))
                    await report_llm_token_usage(
                        LLMTokenUsage(
                            input_tokens=in_est,
                            output_tokens=out_est,
                            total_tokens=in_est + out_est,
                            is_estimated=True,
                        )
                    )
                logger.info(
                    "Structured dict output validated [schema=%s | model=%s | elapsed=%dms]",
                    schema_name,
                    model_name,
                    elapsed_ms,
                )
                return validated
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            logger.info(
                "Native structured output unavailable for %s on %s after %dms (%s: %s); "
                "falling back to streamed JSON-schema prompt",
                schema_name,
                model_name,
                elapsed_ms,
                type(exc).__name__,
                exc,
            )

    schema_json = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False, indent=2)
    fallback_system = (
        f"{system_prompt}\n\n"
        "请严格只输出一个符合以下 JSON Schema 的合法 JSON 对象（不要输出多余解释）：\n"
        f"{schema_json}"
    )
    raw_text = await _collect_llm_text(
        llm,
        [SystemMessage(content=fallback_system), HumanMessage(content=user_prompt)],
        label=f"structured_fallback:{schema_name}",
    )
    json_str = extract_json_payload(raw_text)

    try:
        return schema_cls.model_validate_json(json_str)
    except ValidationError as first_err:
        logger.warning(
            "Structured JSON validation failed on first pass for %s (%s); requesting repair",
            schema_name,
            first_err,
        )
        repair_prompt = (
            f"上一轮输出的 JSON 未通过 Schema 校验：\n{first_err}\n\n"
            f"原始输出：\n{json_str}\n\n"
            "请修正字段名与类型，仅返回修复后的合法 JSON 对象。"
        )
        repaired_text = await _collect_llm_text(
            llm,
            [SystemMessage(content=fallback_system), HumanMessage(content=repair_prompt)],
            label=f"structured_repair:{schema_name}",
        )
        repaired_json = extract_json_payload(repaired_text)
        try:
            return schema_cls.model_validate_json(repaired_json)
        except ValidationError as second_err:
            logger.error(
                "Structured JSON validation failed after repair for %s: %s",
                schema_name,
                second_err,
            )
            raise StructuredOutputParseError(
                f"Structured output validation failed for {schema_name}: {second_err}"
            ) from second_err


async def invoke_coder_llm(llm: Any, system_prompt: str, user_prompt: str) -> str:
    """Stream Coder LLM tokens and extract clean Python source code."""
    raw_text = await _collect_llm_text(
        llm,
        [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)],
        label="coder_drawsvg",
    )
    return extract_python_code(raw_text)
