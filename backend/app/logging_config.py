"""Centralized console and rotating-file logging setup for Master Chef AI backend."""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import settings

_LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_CONSOLE_HANDLER_TAG = "_master_chef_console_handler"
_FILE_HANDLER_TAG = "_master_chef_file_handler"


def resolve_log_file_path() -> Path:
    """Resolve the active backend log path, following `sqlite_db_path` parent by default."""
    if settings.log_file_path is not None:
        return settings.log_file_path
    return settings.sqlite_db_path.parent / "logs" / "backend.log"


def configure_app_logging(log_path: Path | None = None) -> Path:
    """Attach idempotent console and rotating file handlers to the `app` logger hierarchy."""
    target_path = (log_path or resolve_log_file_path()).resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    app_logger = logging.getLogger("app")
    app_logger.setLevel(logging.INFO)

    formatter = logging.Formatter(fmt=_LOG_FORMAT, datefmt=_DATE_FORMAT)

    has_console = any(
        getattr(handler, _CONSOLE_HANDLER_TAG, False) for handler in app_logger.handlers
    )
    if not has_console:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        setattr(console_handler, _CONSOLE_HANDLER_TAG, True)
        app_logger.addHandler(console_handler)

    active_file_handler: RotatingFileHandler | None = None
    for handler in list(app_logger.handlers):
        if getattr(handler, _FILE_HANDLER_TAG, False) and isinstance(handler, RotatingFileHandler):
            if Path(handler.baseFilename).resolve() == target_path:
                active_file_handler = handler
            else:
                app_logger.removeHandler(handler)
                handler.close()

    if active_file_handler is None:
        file_handler = RotatingFileHandler(
            target_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        setattr(file_handler, _FILE_HANDLER_TAG, True)
        app_logger.addHandler(file_handler)

    return target_path
