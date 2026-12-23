"""OpenAI-compatible dual-model client factory (Planner vs Coder)."""

from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.config import settings


def get_planner_llm() -> ChatOpenAI:
    """Create ChatOpenAI instance configured for recipe planning and visual spec design."""
    return ChatOpenAI(
        model=settings.planner_model,
        api_key=SecretStr(settings.llm_api_key),
        base_url=settings.llm_base_url,
        timeout=settings.llm_request_timeout_sec,
        temperature=0.3,
    )


def get_coder_llm() -> ChatOpenAI:
    """Create ChatOpenAI instance configured for deterministic Python SVG code generation."""
    return ChatOpenAI(
        model=settings.coder_model,
        api_key=SecretStr(settings.llm_api_key),
        base_url=settings.llm_base_url,
        timeout=settings.llm_request_timeout_sec,
        temperature=0.2,
    )
