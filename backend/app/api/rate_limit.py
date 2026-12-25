"""SQLite-backed atomic daily task quota enforcement for anonymous browser UUIDs."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiosqlite

from app.config import settings
from app.storage.database import (
    CREATE_GENERATION_QUOTA_LOGS_TABLE_SQL,
    CREATE_QUOTA_LOGS_CLIENT_DATE_INDEX_SQL,
    CREATE_QUOTA_LOGS_DATE_INDEX_SQL,
)

RateLimitScope = Literal["uuid_daily", "global_daily"]

_FALLBACK_SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")
_QUOTA_LOCKS: dict[Path, asyncio.Lock] = {}


class RateLimitExceededError(Exception):
    """Raised when either per-UUID daily quota or global daily total task quota is exhausted."""

    def __init__(
        self,
        *,
        scope: RateLimitScope,
        limit: int,
        used: int,
        date_key: str,
        retry_after_sec: int,
        detail: str,
    ) -> None:
        super().__init__(detail)
        self.scope = scope
        self.limit = limit
        self.used = used
        self.date_key = date_key
        self.retry_after_sec = max(1, retry_after_sec)
        self.detail = detail


def _get_quota_lock(db_path: Path) -> asyncio.Lock:
    resolved = db_path.resolve()
    lock = _QUOTA_LOCKS.get(resolved)
    if lock is None:
        lock = asyncio.Lock()
        _QUOTA_LOCKS[resolved] = lock
    return lock


def resolve_rate_limit_tz(tz_name: str | None = None) -> tzinfo:
    """Resolve configured IANA timezone with a safe UTC+8 fallback on minimal tzdata systems."""
    target = (tz_name or settings.rate_limit_timezone or "Asia/Shanghai").strip()
    if target.upper() == "UTC":
        return UTC
    try:
        return ZoneInfo(target)
    except ZoneInfoNotFoundError:
        if target == "Asia/Shanghai":
            return _FALLBACK_SHANGHAI_TZ
        raise


def compute_daily_window(
    now: datetime | None = None,
    tz_name: str | None = None,
) -> tuple[str, int, datetime]:
    """Return `(date_key, retry_after_sec, aware_utc_now)` for the configured natural-day window."""
    tz = resolve_rate_limit_tz(tz_name)
    base_now = now if now is not None else datetime.now(UTC)
    if base_now.tzinfo is None:
        base_now = base_now.replace(tzinfo=UTC)
    utc_now = base_now.astimezone(UTC)
    local_now = utc_now.astimezone(tz)
    date_key = local_now.strftime("%Y-%m-%d")

    next_midnight = (local_now + timedelta(days=1)).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    retry_after_sec = max(1, int((next_midnight - local_now).total_seconds()))
    return date_key, retry_after_sec, utc_now


async def acquire_daily_generation_quota(
    db_path: Path,
    *,
    recipe_id: str,
    client_id: str,
    now: datetime | None = None,
) -> str:
    """Atomically verify per-UUID and global daily limits and record the new task in SQLite.

    Returns the `date_key` (`YYYY-MM-DD`) under which the task was recorded.
    Raises `RateLimitExceededError` (rolling back cleanly) if either configured limit is reached.
    """
    per_uuid_limit = settings.rate_limit_daily_per_uuid
    daily_total_limit = settings.rate_limit_daily_total
    date_key, retry_after_sec, utc_now = compute_daily_window(now=now)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with _get_quota_lock(db_path):
        async with aiosqlite.connect(db_path, isolation_level=None) as db:
            await db.execute("PRAGMA journal_mode=WAL;")
            await db.execute("PRAGMA busy_timeout=5000;")
            await db.execute(CREATE_GENERATION_QUOTA_LOGS_TABLE_SQL)
            await db.execute(CREATE_QUOTA_LOGS_DATE_INDEX_SQL)
            await db.execute(CREATE_QUOTA_LOGS_CLIENT_DATE_INDEX_SQL)

            await db.execute("BEGIN IMMEDIATE;")
            try:
                if per_uuid_limit is not None:
                    cursor = await db.execute(
                        """
                        SELECT COUNT(*) FROM generation_quota_logs
                        WHERE date_key = ? AND client_id = ?
                        """,
                        (date_key, client_id),
                    )
                    row = await cursor.fetchone()
                    uuid_used = int(row[0]) if row else 0
                    if uuid_used >= per_uuid_limit:
                        raise RateLimitExceededError(
                            scope="uuid_daily",
                            limit=per_uuid_limit,
                            used=uuid_used,
                            date_key=date_key,
                            retry_after_sec=retry_after_sec,
                            detail=(
                                f"今日当前设备生成次数已达上限（{per_uuid_limit}/{per_uuid_limit}），"
                                "请明日再试；您仍可自由浏览精选示例与历史菜谱。"
                            ),
                        )

                if daily_total_limit is not None:
                    cursor = await db.execute(
                        """
                        SELECT COUNT(*) FROM generation_quota_logs
                        WHERE date_key = ?
                        """,
                        (date_key,),
                    )
                    row = await cursor.fetchone()
                    total_used = int(row[0]) if row else 0
                    if total_used >= daily_total_limit:
                        raise RateLimitExceededError(
                            scope="global_daily",
                            limit=daily_total_limit,
                            used=total_used,
                            date_key=date_key,
                            retry_after_sec=retry_after_sec,
                            detail=(
                                f"今日全站生成总次数已达上限（{daily_total_limit}/{daily_total_limit}），"
                                "请明日再试；您仍可自由浏览精选示例与历史菜谱。"
                            ),
                        )

                await db.execute(
                    """
                    INSERT INTO generation_quota_logs (recipe_id, client_id, date_key, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (recipe_id, client_id, date_key, utc_now.isoformat()),
                )
                await db.execute("COMMIT;")
            except BaseException:
                await db.execute("ROLLBACK;")
                raise

    return date_key
