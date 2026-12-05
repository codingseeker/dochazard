"""Tests for hashing and identifiers."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from dochazard.utils.hashing import sha256_bytes, sha256_file
from dochazard.utils.identifiers import (
    document_id,
    file_id_bytes,
    safe_slug,
    stable_digest,
)


def test_sha256_bytes() -> None:
    assert sha256_bytes(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_sha256_file(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"abc")
    assert sha256_file(path) == hashlib.sha256(b"abc").hexdigest()


def test_sha256_file_chunked(tmp_path: Path) -> None:
    path = tmp_path / "data.bin"
    path.write_bytes(b"abc" * 1000)
    assert sha256_file(path, chunk_size=7) == hashlib.sha256(b"abc" * 1000).hexdigest()


def test_stable_digest_is_deterministic() -> None:
    assert stable_digest(1, "a", b"b") == stable_digest(1, "a", b"b")
    assert stable_digest(1, "a") != stable_digest(2, "a")


def test_document_id_shape() -> None:
    value = document_id(1, "x")
    assert len(value) == 32
    assert all(character in "0123456789abcdef" for character in value)


def test_file_id_bytes_shape() -> None:
    assert len(file_id_bytes(1, "x")) == 16


def test_safe_slug() -> None:
    assert safe_slug("Hello, World!") == "hello-world"
    assert safe_slug("///") == "artifact"
    assert safe_slug("a" * 100, max_length=10) == "a" * 10


def test_identifier_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        stable_digest(-1)
    with pytest.raises(TypeError):
        stable_digest(1, 2)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        safe_slug("x", max_length=0)
