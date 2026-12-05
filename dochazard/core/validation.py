from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfDictionary,
    PdfName,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfString,
)
from dochazard.core.parser import Parser, PdfParseError
from dochazard.core.references import check_references
from dochazard.core.xref import XrefTable, find_startxref, parse_xref
from dochazard.utils.hashing import sha256_bytes, sha256_file

__all__ = [
    "ValidationIssue",
    "ValidationResult",
    "validate_pdf_bytes",
    "validate_pdf_file",
]

HEADER_RE = re.compile(rb"%PDF-(\d+\.\d+)")
DEFAULT_MAX_BYTES = 50 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    code: str
    message: str
    severity: str = "error"
    object_number: int | None = None

    def __post_init__(self) -> None:
        if self.severity not in {"error", "warning"}:
            raise ValueError("severity must be 'error' or 'warning'")

    @property
    def is_error(self) -> bool:
        return self.severity == "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "object_number": self.object_number,
        }


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    issues: tuple[ValidationIssue, ...]
    sha256: str
    version: str | None = None
    object_count: int = 0
    path: str | None = None

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.is_error)

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if not issue.is_error)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "path": self.path,
            "sha256": self.sha256,
            "version": self.version,
            "object_count": self.object_count,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "issues": [issue.to_dict() for issue in self.issues],
        }


class _ObjectResolver:
    def __init__(self, data: bytes, xref: XrefTable) -> None:
        self.data = data
        self.xref = xref
        self.cache: dict[int, IndirectObject | None] = {}
        self.active: set[int] = set()

    def resolve(self, reference: PdfReference) -> PdfObject | None:
        obj = self.get(reference.object_number)
        if obj is None or obj.generation != reference.generation:
            return None
        return obj.value

    def get(self, number: int) -> IndirectObject | None:
        if number in self.cache:
            return self.cache[number]
        entry = self.xref.entries.get(number)
        if entry is None or not entry.in_use:
            self.cache[number] = None
            return None
        if number in self.active:
            raise PdfParseError("cyclic reference while resolving stream length", entry.offset)
        self.active.add(number)
        try:
            parser = Parser(self.data, entry.offset, self.resolve)
            obj = parser.parse_indirect_object()
        finally:
            self.active.discard(number)
        self.cache[number] = obj
        return obj


def _check_page_tree(
    objects: dict[int, IndirectObject],
    catalog: PdfDictionary,
    issues: list[ValidationIssue],
) -> None:
    pages_ref = catalog.get("Pages")
    if pages_ref is None:
        issues.append(
            ValidationIssue(
                code="catalog-missing-pages",
                message="catalog dictionary does not contain /Pages",
            )
        )
        return
    if not isinstance(pages_ref, PdfReference):
        issues.append(
            ValidationIssue(
                code="catalog-pages-not-reference",
                message="/Pages must be an indirect reference",
            )
        )
        return

    pages_obj = objects.get(pages_ref.object_number)
    if pages_obj is None or pages_obj.generation != pages_ref.generation:
        return
    pages = pages_obj.value
    if not isinstance(pages, PdfDictionary):
        issues.append(
            ValidationIssue(
                code="page-tree-not-dictionary",
                message="/Pages does not resolve to a dictionary",
                object_number=pages_ref.object_number,
            )
        )
        return

    type_value = pages.get("Type")
    if not isinstance(type_value, PdfName) or type_value.value != b"Pages":
        issues.append(
            ValidationIssue(
                code="page-tree-wrong-type",
                message="page tree root does not have /Type /Pages",
                severity="warning",
                object_number=pages_ref.object_number,
            )
        )

    kids = pages.get("Kids")
    if not isinstance(kids, PdfArray):
        issues.append(
            ValidationIssue(
                code="page-tree-missing-kids",
                message="page tree root does not contain a /Kids array",
                object_number=pages_ref.object_number,
            )
        )
    count = pages.get("Count")
    if not isinstance(count, PdfNumber) or not count.is_integer or int(count.value) < 0:
        issues.append(
            ValidationIssue(
                code="page-tree-invalid-count",
                message="page tree root does not contain a non-negative integer /Count",
                object_number=pages_ref.object_number,
            )
        )


def validate_pdf_bytes(
    data: bytes,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    path: str | Path | None = None,
) -> ValidationResult:

    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    data = bytes(data)
    digest = sha256_bytes(data)
    path_text = str(path) if path is not None else None

    if len(data) > max_bytes:
        return ValidationResult(
            valid=False,
            issues=(
                ValidationIssue(
                    code="file-too-large",
                    message=f"document is {len(data)} bytes; limit is {max_bytes}",
                ),
            ),
            sha256=digest,
            path=path_text,
        )

    issues: list[ValidationIssue] = []

    header = HEADER_RE.match(data)
    version: str | None = None
    if header is None:
        issues.append(
            ValidationIssue(code="invalid-header", message="file does not start with %PDF-x.y")
        )
    else:
        version = header.group(1).decode("ascii")
        if not data.startswith(b"%PDF-", 0):
            issues.append(ValidationIssue(code="invalid-header", message="invalid PDF header"))
        if b"%\xe2\xe3\xcf\xd3" not in data[:1024]:
            issues.append(
                ValidationIssue(
                    code="missing-binary-comment",
                    message="header does not include the recommended binary comment",
                    severity="warning",
                )
            )

    eof_index = data.rfind(b"%%EOF")
    if eof_index == -1:
        issues.append(ValidationIssue(code="missing-eof", message="%%EOF marker not found"))
    elif data[eof_index + 5 :].strip():
        issues.append(
            ValidationIssue(
                code="trailing-data-after-eof",
                message="non-whitespace data appears after %%EOF",
                severity="warning",
            )
        )

    try:
        start_offset = find_startxref(data)
        xref = parse_xref(data, start_offset)
    except PdfParseError as exc:
        issues.append(ValidationIssue(code="xref-parse-error", message=str(exc)))
        return ValidationResult(
            valid=False,
            issues=tuple(issues),
            sha256=digest,
            version=version,
            path=path_text,
        )

    if xref.trailer.get("Size") is None:
        issues.append(
            ValidationIssue(code="trailer-missing-size", message="trailer does not contain /Size")
        )
    elif not isinstance(xref.trailer.get("Size"), PdfNumber):
        issues.append(
            ValidationIssue(code="trailer-invalid-size", message="trailer /Size is not a number")
        )
    else:
        size_value = xref.trailer.get("Size")
        assert isinstance(size_value, PdfNumber)
        if not size_value.is_integer or int(size_value.value) < 1:
            issues.append(
                ValidationIssue(
                    code="trailer-invalid-size",
                    message="trailer /Size must be a positive integer",
                )
            )
        elif xref.entries and int(size_value.value) < max(xref.entries) + 1:
            issues.append(
                ValidationIssue(
                    code="trailer-size-too-small",
                    message="/Size is smaller than the highest xref object number",
                )
            )

    root = xref.trailer.get("Root")
    if not isinstance(root, PdfReference):
        issues.append(
            ValidationIssue(
                code="trailer-missing-root",
                message="trailer /Root must be an indirect reference",
            )
        )

    info = xref.trailer.get("Info")
    if info is not None and not isinstance(info, PdfReference):
        issues.append(
            ValidationIssue(
                code="trailer-invalid-info",
                message="trailer /Info must be an indirect reference",
                severity="warning",
            )
        )

    file_id = xref.trailer.get("ID")
    if file_id is not None and (
        not isinstance(file_id, PdfArray)
        or len(file_id) != 2
        or not all(isinstance(item, PdfString) for item in file_id.items)
    ):
        issues.append(
            ValidationIssue(
                code="trailer-invalid-id",
                message="trailer /ID must be an array of two strings",
                severity="warning",
            )
        )

    if 0 in xref.entries and xref.entries[0].in_use:
        issues.append(
            ValidationIssue(
                code="xref-object-zero-in-use",
                message="object 0 must be a free entry",
                severity="warning",
            )
        )

    resolver = _ObjectResolver(data, xref)
    objects: dict[int, IndirectObject] = {}
    seen_offsets: dict[int, int] = {}

    for number, entry in sorted(xref.entries.items()):
        if not entry.in_use:
            continue
        if entry.offset in seen_offsets:
            issues.append(
                ValidationIssue(
                    code="duplicate-xref-offset",
                    message=f"objects {seen_offsets[entry.offset]} and {number} share an offset",
                    object_number=number,
                )
            )
        else:
            seen_offsets[entry.offset] = number

        try:
            obj = resolver.get(number)
        except (PdfParseError, ValueError, TypeError) as exc:
            issues.append(
                ValidationIssue(
                    code="object-parse-error",
                    message=str(exc),
                    object_number=number,
                )
            )
            continue

        if obj is None:
            issues.append(
                ValidationIssue(
                    code="missing-object",
                    message=f"xref entry for object {number} does not resolve",
                    object_number=number,
                )
            )
            continue
        if obj.object_number != number:
            issues.append(
                ValidationIssue(
                    code="object-number-mismatch",
                    message=f"xref entry {number} points to object {obj.object_number}",
                    object_number=number,
                )
            )
            continue
        if obj.generation != entry.generation:
            issues.append(
                ValidationIssue(
                    code="object-generation-mismatch",
                    message=f"xref generation {entry.generation} does not match object generation {obj.generation}",
                    object_number=number,
                )
            )
            continue
        objects[number] = obj

    trailer_references: list[tuple[str, PdfReference]] = []
    if isinstance(root, PdfReference):
        trailer_references.append(("trailer /Root", root))
    if isinstance(info, PdfReference):
        trailer_references.append(("trailer /Info", info))

    for invalid in check_references(objects, trailer_references):
        reference = invalid.reference
        issues.append(
            ValidationIssue(
                code="invalid-reference",
                message=(
                    f"{invalid.source} contains reference "
                    f"{reference.object_number} {reference.generation} R, "
                    "which does not resolve"
                ),
                object_number=reference.object_number,
            )
        )

    if isinstance(root, PdfReference):
        root_obj = objects.get(root.object_number)
        if root_obj is not None and root_obj.generation == root.generation:
            if not isinstance(root_obj.value, PdfDictionary):
                issues.append(
                    ValidationIssue(
                        code="root-not-dictionary",
                        message="/Root does not resolve to a dictionary",
                        object_number=root.object_number,
                    )
                )
            else:
                catalog = root_obj.value
                root_type = catalog.get("Type")
                if not isinstance(root_type, PdfName) or root_type.value != b"Catalog":
                    issues.append(
                        ValidationIssue(
                            code="root-wrong-type",
                            message="/Root dictionary does not have /Type /Catalog",
                            severity="warning",
                            object_number=root.object_number,
                        )
                    )
                _check_page_tree(objects, catalog, issues)

    if isinstance(info, PdfReference):
        info_obj = objects.get(info.object_number)
        if (
            info_obj is not None
            and info_obj.generation == info.generation
            and not isinstance(info_obj.value, PdfDictionary)
        ):
            issues.append(
                ValidationIssue(
                    code="info-not-dictionary",
                    message="/Info does not resolve to a dictionary",
                    object_number=info.object_number,
                )
            )

    valid = not any(issue.is_error for issue in issues)
    return ValidationResult(
        valid=valid,
        issues=tuple(issues),
        sha256=digest,
        version=version,
        object_count=len(objects),
        path=path_text,
    )


def validate_pdf_file(
    path: str | Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> ValidationResult:

    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(file_path)
    if not file_path.is_file():
        raise IsADirectoryError(file_path)
    size = file_path.stat().st_size
    if size > max_bytes:
        return ValidationResult(
            valid=False,
            issues=(
                ValidationIssue(
                    code="file-too-large",
                    message=f"document is {size} bytes; limit is {max_bytes}",
                ),
            ),
            sha256=sha256_file(file_path),
            path=str(file_path),
        )
    return validate_pdf_bytes(file_path.read_bytes(), max_bytes=max_bytes, path=file_path)
