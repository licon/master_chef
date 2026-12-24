"""FastAPI header dependencies for browser-scoped anonymous client UUID identification."""

import re
from typing import Annotated

from fastapi import Header, HTTPException

CLIENT_ID_HEADER = "X-Client-Id"
CLIENT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")


def validate_client_id(raw_value: str) -> str:
    """Validate that a client identifier is a clean 8-64 char UUID/alphanumeric token."""
    cleaned = raw_value.strip()
    if not CLIENT_ID_PATTERN.fullmatch(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Invalid X-Client-Id header format (expected 8-64 alphanumeric/UUID characters)",
        )
    return cleaned


def require_client_id(
    x_client_id: Annotated[str | None, Header(alias=CLIENT_ID_HEADER)] = None,
) -> str:
    """Require a valid `X-Client-Id` request header for mutating/generation endpoints."""
    if x_client_id is None or not x_client_id.strip():
        raise HTTPException(
            status_code=400,
            detail="Missing required X-Client-Id header",
        )
    return validate_client_id(x_client_id)


def optional_client_id(
    x_client_id: Annotated[str | None, Header(alias=CLIENT_ID_HEADER)] = None,
) -> str | None:
    """Extract optional `X-Client-Id` header; validate format when provided."""
    if x_client_id is None or not x_client_id.strip():
        return None
    return validate_client_id(x_client_id)
