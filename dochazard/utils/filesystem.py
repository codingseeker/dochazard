"""Filesystem helpers with explicit overwrite and size rules."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

__all__ = [
    "FilesystemError",
    "OutputExistsError",
    "OutputPathError",
    "ensure_directory",
    "iter_pdf_files",
    "resolve_output_path",
    "write_bytes",
]


class FilesystemError(RuntimeError):
    """Base class for output path failures."""


class OutputExistsError(FilesystemError):
    """Raised when an output file exists and overwrite was not requested."""


class OutputPathError(FilesystemError):
    """Raised when an output path is not usable."""


def resolve_output_path(output: str | Path, default_filename: str) -> Path:
    """Resolve a CLI output argument to a concrete file path.

    An existing directory, a trailing separator, or a path without a file
    suffix is treated as a directory.  Anything else is treated as a file.
    """

    if not default_filename or Path(default_filename).name != default_filename:
        raise OutputPathError("default_filename must be a plain filename")

    raw = str(output)
    path = Path(raw).expanduser()
    if path.exists():
        if path.is_dir():
            return path / default_filename
        return path
    if raw.endswith(("/", os.sep)):
        return path / default_filename
    if path.suffix:
        return path
    return path / default_filename


def ensure_directory(path: str | Path) -> Path:
    """Create a directory, refusing to replace a non-directory."""

    directory = Path(path).expanduser()
    if directory.exists() and not directory.is_dir():
        raise OutputPathError(f"not a directory: {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def write_bytes(
    path: str | Path,
    data: bytes,
    *,
    force: bool = False,
    max_bytes: int | None = None,
) -> Path:
    """Atomically write bytes without overwriting unless ``force`` is true."""

    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    payload = bytes(data)
    if max_bytes is not None and len(payload) > max_bytes:
        raise OutputPathError(
            f"artifact is {len(payload)} bytes, exceeding the {max_bytes}-byte limit"
        )

    target = Path(path).expanduser()
    if target.exists() and target.is_dir():
        raise OutputPathError(f"output path is a directory: {target}")
    if target.exists() and not force:
        raise OutputExistsError(f"output file already exists: {target}")

    parent = target.parent
    ensure_directory(parent)

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)

        if force:
            os.replace(temporary, target)
        else:
            try:
                os.link(temporary, target)
            except FileExistsError as exc:
                raise OutputExistsError(f"output file already exists: {target}") from exc
            finally:
                temporary.unlink(missing_ok=True)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise

    return target


def iter_pdf_files(path: str | Path) -> Iterator[Path]:
    """Yield PDF files from a file or directory, sorted for determinism."""

    source = Path(path).expanduser()
    if not source.exists():
        raise FileNotFoundError(source)
    if source.is_file():
        if source.suffix.lower() != ".pdf":
            raise OutputPathError(f"not a PDF file: {source}")
        yield source
        return
    if not source.is_dir():
        raise OutputPathError(f"not a file or directory: {source}")

    yield from sorted(
        item for item in source.rglob("*") if item.is_file() and item.suffix.lower() == ".pdf"
    )
