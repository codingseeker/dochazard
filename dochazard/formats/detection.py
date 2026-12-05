from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

from dochazard.formats.models import (
    DetectionResult,
    Finding,
    Severity,
    SignalComparison,
    normalise_extension,
)

__all__ = [
    "EXTENSION_FORMATS",
    "MIME_FORMATS",
    "classify_target",
    "compare_signals",
    "magic_format",
    "mime_for_extension",
    "normalise_mime",
    "signals_for_path",
]

_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")

EXTENSION_FORMATS: dict[str, tuple[str, ...]] = {
    ".pdf": ("pdf",),
    ".png": ("png",),
    ".jpg": ("jpeg",),
    ".jpeg": ("jpeg",),
    ".jpe": ("jpeg",),
    ".gif": ("gif",),
    ".webp": ("webp",),
    ".tif": ("tiff",),
    ".tiff": ("tiff",),
    ".bmp": ("bmp",),
    ".dib": ("bmp",),
    ".txt": ("txt",),
    ".text": ("txt",),
    ".md": ("markdown",),
    ".markdown": ("markdown",),
    ".mdown": ("markdown",),
    ".html": ("html",),
    ".htm": ("html",),
    ".xhtml": ("html",),
    ".xml": ("xml",),
    ".svg": ("svg",),
    ".rtf": ("rtf",),
    ".zip": ("zip",),
    ".docx": ("docx",),
    ".pptx": ("pptx",),
    ".xlsx": ("xlsx",),
    ".odt": ("odt",),
    ".ods": ("ods",),
    ".odp": ("odp",),
    ".epub": ("epub",),
    ".gz": ("gzip",),
    ".gzip": ("gzip",),
    ".tgz": ("gzip", "tar"),
    ".tar": ("tar",),
}

MIME_FORMATS: dict[str, tuple[str, ...]] = {
    "application/pdf": ("pdf",),
    "image/png": ("png",),
    "image/jpeg": ("jpeg",),
    "image/gif": ("gif",),
    "image/webp": ("webp",),
    "image/tiff": ("tiff",),
    "image/bmp": ("bmp",),
    "text/plain": ("txt",),
    "text/markdown": ("markdown",),
    "text/x-markdown": ("markdown",),
    "text/html": ("html",),
    "application/xhtml+xml": ("html",),
    "application/xml": ("xml",),
    "text/xml": ("xml",),
    "image/svg+xml": ("svg",),
    "application/rtf": ("rtf",),
    "text/rtf": ("rtf",),
    "application/zip": ("zip",),
    "application/x-zip-compressed": ("zip",),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("docx",),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ("pptx",),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ("xlsx",),
    "application/vnd.oasis.opendocument.text": ("odt",),
    "application/vnd.oasis.opendocument.spreadsheet": ("ods",),
    "application/vnd.oasis.opendocument.presentation": ("odp",),
    "application/epub+zip": ("epub",),
    "application/gzip": ("gzip",),
    "application/x-gzip": ("gzip",),
    "application/x-tar": ("tar",),
}

_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".jpe": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
    ".dib": "image/bmp",
    ".txt": "text/plain",
    ".text": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".html": "text/html",
    ".htm": "text/html",
    ".xhtml": "application/xhtml+xml",
    ".xml": "application/xml",
    ".svg": "image/svg+xml",
    ".rtf": "application/rtf",
    ".zip": "application/zip",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".epub": "application/epub+zip",
    ".gz": "application/gzip",
    ".gzip": "application/gzip",
    ".tgz": "application/gzip",
    ".tar": "application/x-tar",
}


def normalise_mime(mime_type: str | None) -> str | None:
    if mime_type is None:
        return None
    cleaned = mime_type.split(";", 1)[0].strip().lower()
    return cleaned or None


def mime_for_extension(extension: str | None) -> str | None:
    return _MIME_BY_EXTENSION.get(normalise_extension(extension) or "")


def signals_for_path(path: str | Path) -> tuple[str | None, str | None]:
    suffix = normalise_extension(Path(path).suffix)
    return suffix, mime_for_extension(suffix)


def classify_target(target: str) -> str:
    value = target.strip()
    if not value:
        return "empty"
    lowered = value.lower()
    if lowered.startswith(("javascript:", "vbscript:")):
        return "javascript"
    if lowered.startswith("data:"):
        return "data"
    if lowered.startswith("file:"):
        return "file"
    if lowered.startswith(("javascript&#58;", "javascript%3a")):
        return "javascript"
    if value.startswith("//") or value.startswith("\\\\"):
        return "external"
    match = _SCHEME_RE.match(value)
    if match:
        scheme = match.group(1).lower()
        if scheme in {"http", "https", "ftp"}:
            return "external"
        if scheme == "mailto":
            return "mailto"
        return scheme
    if value.startswith("#"):
        return "fragment"
    return "relative"


def magic_format(data: bytes) -> str | None:
    head = data[:4096]
    if head.startswith(b"%PDF-") or b"%PDF-" in head[:1024]:
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")):
        return "tiff"
    if head.startswith(b"BM") and len(head) >= 18:
        return "bmp"
    if (
        head.startswith(b"PK\x03\x04")
        or head.startswith(b"PK\x05\x06")
        or head.startswith(b"PK\x07\x08")
    ):
        return "zip"
    if head.startswith(b"\x1f\x8b"):
        return "gzip"
    if len(head) >= 512 and head[257:262] == b"ustar":
        return "tar"
    stripped = head.lstrip()
    if stripped.startswith(b"{\\rtf"):
        return "rtf"
    lowered = stripped[:512].lower()
    if lowered.startswith(b"<!doctype html") or lowered.startswith(b"<html"):
        return "html"
    if stripped.startswith(b"<?xml"):
        if b"<svg" in stripped.lower():
            return "svg"
        return "xml"
    if stripped.startswith(b"<svg"):
        return "svg"
    return None


def _format_chain(formats: Iterable[str]) -> str:
    return ", ".join(formats)


def compare_signals(
    detected: DetectionResult | None,
    *,
    extension: str | None = None,
    declared_mime: str | None = None,
) -> SignalComparison:
    normalised = normalise_extension(extension)
    mime = normalise_mime(declared_mime)
    extension_formats = EXTENSION_FORMATS.get(normalised or "", ())
    mime_formats = MIME_FORMATS.get(mime or "", ())
    findings: list[Finding] = []

    if normalised is None:
        findings.append(
            Finding(
                code="no-extension",
                message="no filename extension was provided",
                severity=Severity.INFO,
            )
        )
    elif not extension_formats:
        findings.append(
            Finding(
                code="unknown-extension",
                message=f"extension {normalised} is not mapped to a known format",
                severity=Severity.WARNING,
                details={"extension": normalised},
            )
        )
    elif detected is not None and detected.format_id not in extension_formats:
        findings.append(
            Finding(
                code="extension-mismatch",
                message=(
                    f"extension {normalised} implies {_format_chain(extension_formats)} "
                    f"but content detected as {detected.format_id}"
                ),
                severity=Severity.WARNING,
                details={
                    "extension": normalised,
                    "expected": list(extension_formats),
                    "detected": detected.format_id,
                },
            )
        )

    if mime is not None:
        if not mime_formats:
            findings.append(
                Finding(
                    code="unknown-mime",
                    message=f"media type {mime} is not mapped to a known format",
                    severity=Severity.WARNING,
                    details={"mime_type": mime},
                )
            )
        elif detected is not None and detected.format_id not in mime_formats:
            findings.append(
                Finding(
                    code="mime-mismatch",
                    message=(
                        f"media type {mime} implies {_format_chain(mime_formats)} "
                        f"but content detected as {detected.format_id}"
                    ),
                    severity=Severity.WARNING,
                    details={
                        "mime_type": mime,
                        "expected": list(mime_formats),
                        "detected": detected.format_id,
                    },
                )
            )

    if extension_formats and mime_formats and not set(extension_formats) & set(mime_formats):
        findings.append(
            Finding(
                code="extension-mime-disagreement",
                message=(
                    f"extension implies {_format_chain(extension_formats)} while "
                    f"media type implies {_format_chain(mime_formats)}"
                ),
                severity=Severity.WARNING,
            )
        )

    if detected is None:
        findings.append(
            Finding(
                code="unknown-format",
                message="content did not match a registered format signature",
                severity=Severity.WARNING,
            )
        )

    known_extension = bool(extension_formats)
    known_mime = bool(mime_formats)
    detected_id = detected.format_id if detected else None
    return SignalComparison(
        detected_format=detected_id,
        extension=normalised,
        extension_formats=extension_formats,
        declared_mime=mime,
        mime_formats=mime_formats,
        extension_matches=(
            detected_id in extension_formats
            if detected_id is not None and known_extension
            else None
        ),
        mime_matches=(
            detected_id in mime_formats if detected_id is not None and known_mime else None
        ),
        findings=tuple(findings),
    )
