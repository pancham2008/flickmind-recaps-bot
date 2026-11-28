"""Shared reliability utilities: atomic JSON I/O with backup/recovery, secret-safe logging, retries, and cleanup."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

T = TypeVar("T")

_SECRET_PATTERNS = [
    re.compile(r"gsk_[A-Za-z0-9_\-]{10,}"),
    re.compile(r"ya29\.[A-Za-z0-9_\-\.]{10,}"),
    re.compile(r"1//[A-Za-z0-9_\-]{15,}"),
    re.compile(r"\b\d{8,12}:[A-Za-z0-9_\-]{25,}\b"),
    re.compile(r"GOCSPX-[A-Za-z0-9_\-]{10,}"),
]


def redact_secrets(text: str) -> str:
    """Mask API keys, OAuth tokens, and Telegram bot tokens before logging."""
    out = str(text)
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    for env_key in (
        "GEMINI_API_KEY",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REFRESH_TOKEN",
        "TELEGRAM_BOT_TOKEN",
    ):
        val = os.environ.get(env_key, "").strip()
        if val and len(val) >= 8 and val in out:
            out = out.replace(val, "[REDACTED]")
    return out


class _RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        return redact_secrets(msg)


def get_logger(name: str = "daily_shorts_bot") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            _RedactingFormatter(
                fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)
        logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
        logger.propagate = False
    return logger


def safe_read_json(path: Path, default: Any) -> Any:
    """Read JSON safely; if corrupted, automatically recover from .bak backup or return default."""
    logger = get_logger("json_io")
    bak_path = path.with_suffix(path.suffix + ".bak")

    for candidate, label in ((path, "primary"), (bak_path, "backup")):
        if not candidate.exists():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(default, dict) and not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            if isinstance(default, list) and not isinstance(data, list):
                raise ValueError("Expected JSON array")
            if label == "backup":
                logger.warning("Recovered %s from backup %s", path.name, bak_path.name)
                atomic_write_json(path, data, create_backup=False)
            return data
        except Exception as exc:
            logger.warning("Failed to parse %s JSON (%s): %s", label, candidate.name, exc)

    return json.loads(json.dumps(default))


def atomic_write_json(path: Path, data: Any, create_backup: bool = True) -> None:
    """Atomically write JSON via temp file + os.replace and preserve a .bak copy of the previous valid file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    # Validate round-trip before touching disk
    json.loads(serialized)

    if create_backup and path.exists():
        bak_path = path.with_suffix(path.suffix + ".bak")
        try:
            shutil.copy2(path, bak_path)
        except OSError:
            pass

    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def retry_with_backoff(
    fn: Callable[[], T],
    retries: int = 3,
    base_delay: float = 1.5,
    max_delay: float = 15.0,
    label: str = "operation",
) -> T:
    """Execute fn with exponential backoff on transient failures."""
    logger = get_logger("retry")
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt >= retries:
                break
            delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
            logger.warning("%s failed (attempt %d/%d): %s — retrying in %.1fs", label, attempt, retries, redact_secrets(str(exc)), delay)
            time.sleep(delay)
    raise RuntimeError(f"{label} failed after {retries} attempts: {redact_secrets(str(last_exc))}")


def cleanup_temp_outputs(output_dir: Path, keep_latest: int = 2) -> int:
    """Remove stale generated media/caption files in output/ while keeping the latest run."""
    if not output_dir.exists():
        return 0
    removed = 0
    for pattern in ("voice_*.mp3", "captions_*.json", "short_*.mp4", "storyboard_*.json"):
        files = sorted(output_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep_latest:]:
            try:
                old.unlink()
                removed += 1
            except OSError:
                pass
    return removed
