"""Tests for filesystem helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.utils.filesystem import (
    OutputExistsError,
    OutputPathError,
    iter_pdf_files,
    resolve_output_path,
    write_bytes,
)


def test_resolve_output_path_existing_directory(tmp_path: Path) -> None:
    assert resolve_output_path(tmp_path, "minimal.pdf") == tmp_path / "minimal.pdf"


def test_resolve_output_path_trailing_separator(tmp_path: Path) -> None:
    assert resolve_output_path(f"{tmp_path}/new", "minimal.pdf") == tmp_path / "new" / "minimal.pdf"


def test_resolve_output_path_pdf_file(tmp_path: Path) -> None:
    target = tmp_path / "custom.pdf"
    assert resolve_output_path(target, "minimal.pdf") == target


def test_resolve_output_path_plain_name_is_directory(tmp_path: Path) -> None:
    assert resolve_output_path(tmp_path / "out", "x.pdf") == tmp_path / "out" / "x.pdf"


def test_resolve_output_path_existing_file_without_suffix(tmp_path: Path) -> None:
    target = tmp_path / "existing"
    target.write_bytes(b"data")
    assert resolve_output_path(target, "minimal.pdf") == target


def test_write_bytes_creates_parents(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "file.bin"
    written = write_bytes(target, b"data")
    assert written == target
    assert target.read_bytes() == b"data"


def test_write_bytes_refuses_overwrite(tmp_path: Path) -> None:
    target = tmp_path / "file.bin"
    target.write_bytes(b"old")
    with pytest.raises(OutputExistsError):
        write_bytes(target, b"new")
    assert target.read_bytes() == b"old"


def test_write_bytes_force(tmp_path: Path) -> None:
    target = tmp_path / "file.bin"
    target.write_bytes(b"old")
    write_bytes(target, b"new", force=True)
    assert target.read_bytes() == b"new"


def test_write_bytes_size_limit(tmp_path: Path) -> None:
    with pytest.raises(OutputPathError):
        write_bytes(tmp_path / "file.bin", b"1234", max_bytes=3)


def test_write_bytes_rejects_directory(tmp_path: Path) -> None:
    with pytest.raises(OutputPathError):
        write_bytes(tmp_path, b"data")


def test_iter_pdf_files_sorted(tmp_path: Path) -> None:
    (tmp_path / "b.pdf").write_bytes(b"b")
    (tmp_path / "a.pdf").write_bytes(b"a")
    (tmp_path / "notes.txt").write_bytes(b"n")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "c.PDF").write_bytes(b"c")
    assert [path.name for path in iter_pdf_files(tmp_path)] == ["a.pdf", "b.pdf", "c.PDF"]


def test_iter_pdf_files_single_file(tmp_path: Path) -> None:
    path = tmp_path / "x.pdf"
    path.write_bytes(b"x")
    assert list(iter_pdf_files(path)) == [path]


def test_iter_pdf_files_rejects_non_pdf(tmp_path: Path) -> None:
    path = tmp_path / "x.txt"
    path.write_bytes(b"x")
    with pytest.raises(OutputPathError):
        list(iter_pdf_files(path))


def test_iter_pdf_files_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        list(iter_pdf_files(tmp_path / "missing"))
