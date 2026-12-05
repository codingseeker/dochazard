"""Deterministic identifier helpers."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

__all__ = ["document_id", "file_id_bytes", "safe_slug", "stable_digest"]

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _join(seed: int, parts: Iterable[str | bytes]) -> bytes:
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    material = bytearray(str(seed).encode("ascii"))
    for part in parts:
        if isinstance(part, str):
            encoded = part.encode("utf-8")
        elif isinstance(part, bytes):
            encoded = part
        else:
            raise TypeError("identifier parts must be str or bytes")
        material.extend(b"\x00")
        material.extend(encoded)
    return bytes(material)


def stable_digest(seed: int, *parts: str | bytes) -> bytes:
    """Return a deterministic 32-byte digest for the given inputs."""

    return hashlib.sha256(_join(seed, parts)).digest()


def document_id(seed: int, *parts: str | bytes) -> str:
    """Return a deterministic, human-readable document identifier."""

    return stable_digest(seed, *parts).hex()[:32]


def file_id_bytes(seed: int, *parts: str | bytes) -> bytes:
    """Return a deterministic PDF file identifier (16 bytes)."""

    return stable_digest(seed, *parts)[:16]


def safe_slug(value: str, *, max_length: int = 64) -> str:
    """Convert text into a safe filename component."""

    if max_length < 1:
        raise ValueError("max_length must be positive")
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    if not slug:
        slug = "artifact"
    return slug[:max_length].rstrip("-") or "artifact"
