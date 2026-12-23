"""OpenAI-compatible dual-model client factory, structured output adapter, and code extractor."""

import json
import logging
import re
import time
from typing import Any, TypeVar

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, SecretStr, ValidationError

from app.config import settings

logger = logging.getLogger(__name__)

TSchema = TypeVar("TSchema", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", flags=re.DOTALL | re.IGNORECASE)
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*\n(.*?)```", flags=re.DOTALL | re.IGNORECASE)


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

    if hasattr(llm, "astream"):
        chunks: list[str] = []
        chunk_count = 0
        try:
            async for chunk in llm.astream(messages):
                chunk_count += 1
                raw_piece = getattr(chunk, "content", chunk)
                text_piece = _message_to_text(raw_piece)
                if text_piece:
                    chunks.append(text_piece)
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
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "LLM stream completed [%s | model=%s | elapsed=%dms | chunks=%d | chars=%d]",
            label,
            model_name,
            elapsed_ms,
            chunk_count,
            len(full_text),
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
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    logger.info(
        "LLM invoke completed [%s | model=%s | elapsed=%dms | chars=%d]",
        label,
        model_name,
        elapsed_ms,
        len(full_text),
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
        try:
            structured_runner = llm.with_structured_output(schema_cls)
            parsed = await structured_runner.ainvoke(messages)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            if isinstance(parsed, schema_cls):
                logger.info(
                    "Structured output succeeded [schema=%s | model=%s | elapsed=%dms]",
                    schema_name,
                    model_name,
                    elapsed_ms,
                )
                return parsed
            if isinstance(parsed, dict):
                validated = schema_cls.model_validate(parsed)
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
