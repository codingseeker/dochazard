"""Utility helpers used across DocHazard."""

from __future__ import annotations

from dochazard.utils.filesystem import (
    FilesystemError,
    OutputExistsError,
    OutputPathError,
    ensure_directory,
    iter_pdf_files,
    resolve_output_path,
    write_bytes,
)
from dochazard.utils.hashing import sha256_bytes, sha256_file
from dochazard.utils.identifiers import document_id, file_id_bytes, safe_slug, stable_digest
from dochazard.utils.logging import configure_logging, get_logger

__all__ = [
    "FilesystemError",
    "OutputExistsError",
    "OutputPathError",
    "configure_logging",
    "document_id",
    "ensure_directory",
    "file_id_bytes",
    "get_logger",
    "iter_pdf_files",
    "resolve_output_path",
    "safe_slug",
    "sha256_bytes",
    "sha256_file",
    "stable_digest",
    "write_bytes",
]
