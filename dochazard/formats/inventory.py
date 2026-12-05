from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from dochazard.formats.models import ContainerEntry, InspectionReport

__all__ = [
    "EmbeddedInventory",
    "EmbeddedItem",
    "build_inventory",
]

_EXECUTABLE_SUFFIXES = {
    ".exe",
    ".dll",
    ".scr",
    ".com",
    ".msi",
    ".jar",
    ".lnk",
    ".hta",
    ".cpl",
    ".sys",
    ".drv",
}
_SCRIPT_SUFFIXES = {".js", ".mjs", ".vbs", ".vbe", ".jsx", ".ps1", ".bat", ".cmd", ".sh", ".py"}
_ARCHIVE_SUFFIXES = {".zip", ".gz", ".tgz", ".tar", ".7z", ".rar", ".xz", ".bz2"}
_MACRO_MARKERS = ("vbaproject", "/macro", "macros/", ".bas", "basic/", "scripts/")
_RISKY_FLAGS = {
    "path-traversal",
    "absolute-path",
    "drive-path",
    "symlink",
    "nested-archive",
    "encrypted",
    "duplicate-name",
    "crc-mismatch",
    "unreadable",
}
_FINDING_KINDS = (
    ("macro", ("macro",)),
    ("script", ("script", "javascript", "event-handler")),
    ("external", ("external", "remote", "hyperlink")),
    ("active", ("active", "object", "ole", "embed", "field", "altchunk")),
    ("archive", ("nested-archive",)),
)


@dataclass(frozen=True, slots=True)
class EmbeddedItem:
    name: str
    kind: str
    source: str
    size: int = 0
    media_type: str | None = None
    sha256: str | None = None
    suspicious: bool = False
    flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "kind": self.kind,
            "source": self.source,
            "size": self.size,
            "media_type": self.media_type,
            "sha256": self.sha256,
            "suspicious": self.suspicious,
            "flags": list(self.flags),
        }


@dataclass(frozen=True, slots=True)
class EmbeddedInventory:
    items: tuple[EmbeddedItem, ...]
    counts: dict[str, int]
    suspicious_count: int

    @property
    def suspicious(self) -> tuple[EmbeddedItem, ...]:
        return tuple(item for item in self.items if item.suspicious)

    @property
    def risk_level(self) -> str:
        if any(
            item.suspicious and item.kind in {"executable", "macro", "script"}
            for item in self.items
        ):
            return "high"
        if any(item.kind in {"macro", "script", "external", "active"} for item in self.items):
            return "medium"
        return "low" if not self.items else "informational"

    def to_dict(self) -> dict[str, object]:
        return {
            "items": [item.to_dict() for item in self.items],
            "counts": dict(self.counts),
            "suspicious_count": self.suspicious_count,
            "risk_level": self.risk_level,
        }


def _suffix(name: str) -> str:
    return PurePosixPath(name.replace("\\", "/")).suffix.lower()


def _entry_kind(entry: ContainerEntry) -> str:
    lowered = entry.name.lower().replace("\\", "/")
    suffix = _suffix(lowered)
    media = (entry.media_type or "").lower()
    if any(marker in lowered for marker in _MACRO_MARKERS):
        return "macro"
    if suffix in _EXECUTABLE_SUFFIXES:
        return "executable"
    if suffix in _SCRIPT_SUFFIXES:
        return "script"
    if any(flag == "nested-archive" for flag in entry.flags) or suffix in _ARCHIVE_SUFFIXES:
        return "archive"
    if "/embeddings/" in f"/{lowered}" or "/activex/" in f"/{lowered}":
        return "ole-object"
    if media.startswith(("image/", "audio/", "video/")) or "/media/" in f"/{lowered}":
        return "media"
    return "attachment"


def _entry_suspicious(entry: ContainerEntry, kind: str) -> bool:
    if kind in {"executable", "macro", "script"}:
        return True
    return any(flag in _RISKY_FLAGS for flag in entry.flags)


def _finding_kind(code: str) -> str | None:
    lowered = code.lower()
    for kind, markers in _FINDING_KINDS:
        if any(marker in lowered for marker in markers):
            return kind
    return None


def build_inventory(report: InspectionReport) -> EmbeddedInventory:
    items: list[EmbeddedItem] = []
    seen: set[tuple[str, str]] = set()
    for entry in report.entries:
        if entry.is_directory:
            continue
        kind = _entry_kind(entry)
        suspicious = _entry_suspicious(entry, kind)
        key = (entry.name, kind)
        if key in seen:
            continue
        seen.add(key)
        items.append(
            EmbeddedItem(
                name=entry.name,
                kind=kind,
                source="container",
                size=entry.size,
                media_type=entry.media_type,
                sha256=entry.sha256,
                suspicious=suspicious,
                flags=entry.flags,
            )
        )
    for finding in report.findings:
        finding_kind = _finding_kind(finding.code)
        if finding_kind is None:
            continue
        key = (finding.code, finding_kind)
        if key in seen:
            continue
        seen.add(key)
        items.append(
            EmbeddedItem(
                name=finding.code,
                kind=finding_kind,
                source="finding",
                suspicious=finding_kind in {"macro", "script", "active"}
                or "external" in finding.code,
                flags=(finding.severity.value,),
            )
        )
    counts: dict[str, int] = {}
    for item in items:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    return EmbeddedInventory(
        items=tuple(items),
        counts=dict(sorted(counts.items())),
        suspicious_count=sum(1 for item in items if item.suspicious),
    )
