from __future__ import annotations

from dataclasses import dataclass

from dochazard.formats.models import Finding, Severity

__all__ = [
    "PolyglotIndicator",
    "PolyglotReport",
    "PolyglotSignature",
    "polyglot_findings",
    "scan_polyglots",
]

_DEFAULT_SCAN_BYTES = 1024 * 1024
_MAX_SIGNATURES = 32


@dataclass(frozen=True, slots=True)
class PolyglotSignature:
    format_id: str
    offset: int
    evidence: str

    def to_dict(self) -> dict[str, object]:
        return {
            "format_id": self.format_id,
            "offset": self.offset,
            "evidence": self.evidence,
        }


@dataclass(frozen=True, slots=True)
class PolyglotIndicator:
    primary_format: str
    embedded_formats: tuple[str, ...]
    signatures: tuple[PolyglotSignature, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "primary_format": self.primary_format,
            "embedded_formats": list(self.embedded_formats),
            "signatures": [signature.to_dict() for signature in self.signatures],
        }


@dataclass(frozen=True, slots=True)
class PolyglotReport:
    signatures: tuple[PolyglotSignature, ...]
    indicators: tuple[PolyglotIndicator, ...]

    @property
    def formats(self) -> tuple[str, ...]:
        seen: list[str] = []
        for signature in self.signatures:
            if signature.format_id not in seen:
                seen.append(signature.format_id)
        return tuple(seen)

    @property
    def is_polyglot(self) -> bool:
        return bool(self.indicators)

    def to_dict(self) -> dict[str, object]:
        return {
            "formats": list(self.formats),
            "is_polyglot": self.is_polyglot,
            "signatures": [signature.to_dict() for signature in self.signatures],
            "indicators": [indicator.to_dict() for indicator in self.indicators],
        }


def _search(data: bytes, needle: bytes) -> int:
    return data.find(needle)


def _webp_offset(data: bytes) -> int:
    position = 0
    while True:
        index = data.find(b"RIFF", position)
        if index < 0:
            return -1
        if index + 12 <= len(data) and data[index + 8 : index + 12] == b"WEBP":
            return index
        position = index + 4


def _collect(data: bytes) -> list[PolyglotSignature]:
    hits: list[PolyglotSignature] = []

    def first(format_id: str, needle: bytes, evidence: str) -> None:
        offset = _search(data, needle)
        if offset >= 0:
            hits.append(PolyglotSignature(format_id, offset, evidence))

    def first_any(format_id: str, needles: tuple[bytes, ...], evidence: str) -> None:
        offsets = [
            offset for offset in (_search(data, needle) for needle in needles) if offset >= 0
        ]
        if offsets:
            hits.append(PolyglotSignature(format_id, min(offsets), evidence))

    first("pdf", b"%PDF-", "PDF header")
    first("png", b"\x89PNG\r\n\x1a\n", "PNG signature")
    first("jpeg", b"\xff\xd8\xff", "JPEG start of image")
    first_any("gif", (b"GIF87a", b"GIF89a"), "GIF header")
    offset = _webp_offset(data)
    if offset >= 0:
        hits.append(PolyglotSignature("webp", offset, "RIFF WEBP container"))
    first_any("tiff", (b"II*\x00", b"MM\x00*"), "TIFF header")
    if data.startswith(b"BM"):
        hits.append(PolyglotSignature("bmp", 0, "BMP header"))
    first("zip", b"PK\x03\x04", "ZIP local header")
    first("gzip", b"\x1f\x8b", "GZIP header")
    if len(data) >= 512 and data[257:262] == b"ustar":
        hits.append(PolyglotSignature("tar", 257, "TAR ustar header"))
    first("rtf", b"{\\rtf", "RTF header")
    first_any("html", (b"<!doctype html", b"<html"), "HTML document")
    first("svg", b"<svg", "SVG root element")
    first("xml", b"<?xml", "XML declaration")
    return hits


def _canonical(hits: list[PolyglotSignature]) -> list[PolyglotSignature]:
    ordered = sorted(hits, key=lambda hit: (hit.offset, hit.format_id))
    formats = {hit.format_id for hit in ordered}
    rtf_start = min((hit.offset for hit in ordered if hit.format_id == "rtf"), default=-1)
    filtered: list[PolyglotSignature] = []
    for hit in ordered:
        if hit.format_id == "xml" and ({"svg", "html"} & formats):
            continue
        if hit.format_id in {"html", "svg", "xml"} and rtf_start >= 0 and hit.offset >= rtf_start:
            continue
        filtered.append(hit)
    seen: set[str] = set()
    unique: list[PolyglotSignature] = []
    for hit in filtered:
        if hit.format_id in seen:
            continue
        seen.add(hit.format_id)
        unique.append(hit)
    return unique[:_MAX_SIGNATURES]


def scan_polyglots(
    data: bytes,
    *,
    max_scan_bytes: int = _DEFAULT_SCAN_BYTES,
) -> PolyglotReport:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    if isinstance(max_scan_bytes, bool) or max_scan_bytes < 1:
        raise ValueError("max_scan_bytes must be a positive integer")
    payload = bytes(data[:max_scan_bytes])
    if not payload:
        return PolyglotReport(signatures=(), indicators=())
    signatures = tuple(_canonical(_collect(payload)))
    indicators: list[PolyglotIndicator] = []
    if len({signature.format_id for signature in signatures}) > 1:
        primary = signatures[0].format_id
        embedded = tuple(
            signature.format_id
            for signature in sorted(signatures, key=lambda item: (item.offset, item.format_id))
            if signature.format_id != primary
        )
        indicators.append(
            PolyglotIndicator(
                primary_format=primary,
                embedded_formats=embedded,
                signatures=signatures,
            )
        )
    return PolyglotReport(signatures=signatures, indicators=tuple(indicators))


def polyglot_findings(report: PolyglotReport) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    for indicator in report.indicators:
        findings.append(
            Finding(
                code="polyglot-indicator",
                message=(
                    f"content carries signatures for {indicator.primary_format} and "
                    f"{', '.join(indicator.embedded_formats)}"
                ),
                severity=Severity.WARNING,
                details=indicator.to_dict(),
            )
        )
    return tuple(findings)
