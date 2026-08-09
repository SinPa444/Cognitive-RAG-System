"""Small dependency-free utilities shared across service layers."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path
from typing import Any

_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def validate_identifier(value: str, field_name: str = "identifier") -> str:
    """Validate user/session identifiers before they become keys or paths."""
    cleaned = value.strip()
    if not _IDENTIFIER_PATTERN.fullmatch(cleaned):
        raise ValueError(
            f"{field_name} must be 1–128 characters and contain only letters, "
            "numbers, '.', '_' or '-'."
        )
    return cleaned


def safe_filename(filename: str) -> str:
    """Return a portable filename without allowing a caller to select a path."""
    candidate = Path(filename or "upload").name
    candidate = unicodedata.normalize("NFKC", candidate)
    candidate = re.sub(r"[^\w.()\- ]", "_", candidate, flags=re.UNICODE).strip(" .")
    return candidate[:180] or "upload"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Hash a file incrementally so upload-size limits do not imply RAM usage."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        while chunk := source.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def short_text(value: Any, limit: int = 280) -> str:
    """Create a UI-safe one-line preview without mutating stored source text."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"
