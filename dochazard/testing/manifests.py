from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from dochazard.formats.validation import FormatValidationResult, validate_bytes
from dochazard.testing.fixtures import SAFE_FIXTURES, fixture_for
from dochazard.testing.mutations import mutate

__all__ = [
    "FormatTest",
    "FormatTestManifest",
    "FormatTestRegistry",
    "TestCategory",
    "TestCheck",
    "TestOutcome",
    "TestSafety",
    "get_format_test_registry",
    "select_format_tests",
]

_ID_RE = re.compile(r"^FMT-[A-Z0-9]+-[0-9]{3}$")


class TestCategory(StrEnum):
    STRUCTURE = "structure"
    METADATA = "metadata"
    ACTIVE_CONTENT = "active-content"
    EMBEDDED_CONTENT = "embedded-content"
    MALFORMED = "malformed"
    RESOURCE_LIMIT = "resource-limit"
    POLYGLOT = "polyglot"


class TestSafety(StrEnum):
    SAFE = "safe"
    CONTROLLED = "controlled"
    MALFORMED = "malformed"
    EXTERNAL_REFERENCE = "external-reference"


@dataclass(frozen=True, slots=True)
class FormatTestManifest:
    id: str
    format_id: str
    name: str
    description: str
    category: TestCategory
    generator_id: str
    mutation_id: str | None = None
    mutation_seed: int = 0
    expected_findings: tuple[str, ...] = ()
    expected_valid: bool | None = True
    expected_detected: bool | None = True
    expected_risk: str | None = None
    expected_security_behavior: str = ""
    safety: TestSafety = TestSafety.SAFE
    tags: tuple[str, ...] = ()
    version: str = "1.0.0"

    def __post_init__(self) -> None:
        if not _ID_RE.fullmatch(self.id):
            raise ValueError(f"invalid format test id: {self.id!r}")
        if not self.format_id:
            raise ValueError("format test manifests need a format id")
        for field_name in ("name", "description", "generator_id", "version"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if not isinstance(self.category, TestCategory):
            raise TypeError("category must be a TestCategory")
        if not isinstance(self.safety, TestSafety):
            raise TypeError("safety must be a TestSafety")
        if (
            isinstance(self.mutation_seed, bool)
            or not isinstance(self.mutation_seed, int)
            or self.mutation_seed < 0
        ):
            raise ValueError("mutation_seed must be a non-negative integer")
        if self.expected_valid is not None and not isinstance(self.expected_valid, bool):
            raise TypeError("expected_valid must be a bool or None")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "format_id": self.format_id,
            "name": self.name,
            "description": self.description,
            "category": str(self.category),
            "generator_id": self.generator_id,
            "mutation_id": self.mutation_id,
            "mutation_seed": self.mutation_seed,
            "expected_findings": list(self.expected_findings),
            "expected_valid": self.expected_valid,
            "expected_detected": self.expected_detected,
            "expected_risk": self.expected_risk,
            "expected_security_behavior": self.expected_security_behavior,
            "safety": str(self.safety),
            "tags": list(self.tags),
            "version": self.version,
        }


@dataclass(frozen=True, slots=True)
class TestCheck:
    code: str
    message: str
    passed: bool
    severity: str = "error"

    def __post_init__(self) -> None:
        if not self.code or not self.message:
            raise ValueError("test checks need a code and message")
        if self.severity not in {"error", "warning"}:
            raise ValueError("severity must be 'error' or 'warning'")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "passed": self.passed,
            "severity": self.severity,
        }


@dataclass(frozen=True, slots=True)
class TestOutcome:
    manifest_id: str
    format_id: str
    checks: tuple[TestCheck, ...]
    validation: FormatValidationResult

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks if check.severity == "error")

    @property
    def failed_checks(self) -> tuple[TestCheck, ...]:
        return tuple(check for check in self.checks if not check.passed)

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifest_id": self.manifest_id,
            "format_id": self.format_id,
            "passed": self.passed,
            "checks": [check.to_dict() for check in self.checks],
            "validation": self.validation.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class FormatTest:
    manifest: FormatTestManifest

    @property
    def id(self) -> str:
        return self.manifest.id

    def build(self) -> bytes:
        payload = fixture_for(self.manifest.format_id, seed=self.manifest.mutation_seed)
        if self.manifest.mutation_id is not None:
            payload = mutate(
                payload,
                self.manifest.mutation_id,
                format_id=self.manifest.format_id,
                seed=self.manifest.mutation_seed,
            )
        return payload

    def evaluate(self, payload: bytes | None = None) -> TestOutcome:
        data = self.build() if payload is None else payload
        result = validate_bytes(data, format_id=self.manifest.format_id)
        checks: list[TestCheck] = []
        if self.manifest.expected_detected is not None:
            checks.append(
                TestCheck(
                    "detected",
                    f"format detection is {result.structural.detected}",
                    result.structural.detected == self.manifest.expected_detected,
                )
            )
        if self.manifest.expected_valid is not None:
            checks.append(
                TestCheck(
                    "structural-validity",
                    f"structural validity is {result.structural.valid}",
                    result.structural.valid == self.manifest.expected_valid,
                )
            )
        codes = tuple(finding.code for finding in result.report.findings)
        codes += tuple(finding.code for finding in result.security.observations)
        if result.security.polyglots.is_polyglot:
            codes += ("polyglot-indicator",)
        codes += tuple(item.kind for item in result.security.inventory.items)
        for expected in self.manifest.expected_findings:
            alternatives = tuple(part for part in expected.split("|") if part)
            matched = any(alternative in code for alternative in alternatives for code in codes)
            checks.append(
                TestCheck(
                    f"finding:{expected}",
                    f"finding {expected!r} is present",
                    matched,
                )
            )
        if self.manifest.expected_risk is not None:
            checks.append(
                TestCheck(
                    "security-risk",
                    (
                        f"security risk is {result.security.risk_level!r}; "
                        f"expected {self.manifest.expected_risk!r}"
                    ),
                    result.security.risk_level == self.manifest.expected_risk,
                )
            )
        return TestOutcome(
            manifest_id=self.manifest.id,
            format_id=self.manifest.format_id,
            checks=tuple(checks),
            validation=result,
        )


class FormatTestRegistry:
    def __init__(self) -> None:
        self._tests: dict[str, FormatTest] = {}

    def register(self, test: FormatTest) -> None:
        if test.id in self._tests:
            raise ValueError(f"duplicate format test id: {test.id}")
        self._tests[test.id] = test

    def register_many(self, tests: Iterable[FormatTest]) -> None:
        for test in tests:
            self.register(test)

    def get(self, test_id: str) -> FormatTest:
        test = self._tests.get(test_id)
        if test is None:
            raise KeyError(f"unknown format test id: {test_id}")
        return test

    def all(self) -> tuple[FormatTest, ...]:
        return tuple(self._tests[key] for key in sorted(self._tests))

    def by_format(self, format_id: str) -> tuple[FormatTest, ...]:
        return tuple(test for test in self.all() if test.manifest.format_id == format_id)

    def list(
        self,
        *,
        category: str | TestCategory | None = None,
        format_id: str | None = None,
    ) -> tuple[FormatTest, ...]:
        selected = self.all()
        if format_id is not None:
            selected = tuple(test for test in selected if test.manifest.format_id == format_id)
        if category is not None:
            target = TestCategory(category)
            selected = tuple(test for test in selected if test.manifest.category == target)
        return selected

    def select(
        self,
        test_ids: Iterable[str] = (),
        *,
        format_ids: Iterable[str] = (),
        category: str | TestCategory | None = None,
        all_tests: bool = False,
    ) -> tuple[FormatTest, ...]:
        ids = list(test_ids)
        formats = set(format_ids)
        modes = sum((bool(ids), bool(formats), category is not None, all_tests))
        if modes > 1:
            raise ValueError("choose only one format test selection mode")
        if all_tests:
            selected = self.all()
        elif category is not None:
            selected = self.list(category=category)
        elif formats:
            selected = tuple(test for test in self.all() if test.manifest.format_id in formats)
        elif ids:
            selected = tuple(self.get(test_id) for test_id in ids)
        else:
            raise ValueError("no format test selection was provided")
        return selected

    def categories(self) -> tuple[str, ...]:
        return tuple(sorted({str(test.manifest.category) for test in self._tests.values()}))

    def summary(self) -> dict[str, Any]:
        return {
            "count": len(self._tests),
            "categories": list(self.categories()),
            "tests": [test.manifest.to_dict() for test in self.all()],
        }


def _manifest(
    test_id: str,
    format_id: str,
    name: str,
    category: TestCategory,
    *,
    mutation_id: str | None = None,
    expected_findings: tuple[str, ...] = (),
    expected_valid: bool | None = True,
    expected_risk: str | None = None,
    safety: TestSafety = TestSafety.SAFE,
    description: str = "",
    tags: tuple[str, ...] = (),
) -> FormatTestManifest:
    return FormatTestManifest(
        id=test_id,
        format_id=format_id,
        name=name,
        description=description or f"{format_id} {category} test",
        category=category,
        generator_id=SAFE_FIXTURES[format_id],
        mutation_id=mutation_id,
        expected_findings=expected_findings,
        expected_valid=expected_valid,
        expected_risk=expected_risk,
        safety=safety,
        tags=tags,
    )


_MANIFESTS: tuple[FormatTestManifest, ...] = (
    _manifest("FMT-PDF-001", "pdf", "PDF baseline structure", TestCategory.STRUCTURE),
    _manifest("FMT-PNG-001", "png", "PNG baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-PNG-002",
        "png",
        "PNG truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest(
        "FMT-PNG-003",
        "png",
        "PNG and PDF polyglot",
        TestCategory.POLYGLOT,
        mutation_id="png-pdf-polyglot",
        expected_findings=("polyglot",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-JPEG-001", "jpeg", "JPEG baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-JPEG-002",
        "jpeg",
        "JPEG truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-GIF-001", "gif", "GIF baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-GIF-002",
        "gif",
        "GIF truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing|size-mismatch",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-WEBP-001", "webp", "WebP baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-WEBP-002",
        "webp",
        "WebP truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing|size-mismatch",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-TIFF-001", "tiff", "TIFF baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-TIFF-002",
        "tiff",
        "TIFF truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing|size-mismatch",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-BMP-001", "bmp", "BMP baseline structure", TestCategory.STRUCTURE),
    _manifest(
        "FMT-BMP-002",
        "bmp",
        "BMP truncation",
        TestCategory.MALFORMED,
        mutation_id="truncate",
        expected_findings=("truncated|missing|size-mismatch",),
        expected_valid=None,
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-TXT-001", "txt", "Plain text baseline", TestCategory.STRUCTURE),
    _manifest("FMT-MD-001", "markdown", "Markdown baseline", TestCategory.STRUCTURE),
    _manifest(
        "FMT-MD-002",
        "markdown",
        "Markdown active link",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="markdown-script",
        expected_findings=("markdown-active-url",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-HTML-001", "html", "HTML baseline", TestCategory.STRUCTURE),
    _manifest(
        "FMT-HTML-002",
        "html",
        "HTML inline script",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="html-script",
        expected_findings=("html-script",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-XML-001", "xml", "XML baseline", TestCategory.STRUCTURE),
    _manifest(
        "FMT-XML-002",
        "xml",
        "XML external entity",
        TestCategory.MALFORMED,
        mutation_id="xml-entity",
        expected_findings=("xml-doctype", "xml-external-entity"),
        expected_valid=False,
        expected_risk="high",
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-SVG-001", "svg", "SVG baseline", TestCategory.STRUCTURE),
    _manifest(
        "FMT-SVG-002",
        "svg",
        "SVG inline script",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="svg-script",
        expected_findings=("svg-script",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-RTF-001", "rtf", "RTF baseline", TestCategory.STRUCTURE),
    _manifest(
        "FMT-RTF-002",
        "rtf",
        "RTF embedded object",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="rtf-active",
        expected_findings=("rtf-embedded-object", "rtf-active-field"),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-DOCX-001", "docx", "DOCX baseline package", TestCategory.STRUCTURE),
    _manifest(
        "FMT-DOCX-002",
        "docx",
        "DOCX unsafe container path",
        TestCategory.EMBEDDED_CONTENT,
        mutation_id="zip-slip",
        expected_findings=("zip-unsafe-path",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest(
        "FMT-DOCX-003",
        "docx",
        "DOCX macro-like part",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="zip-macro",
        expected_findings=("macro",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-PPTX-001", "pptx", "PPTX baseline package", TestCategory.STRUCTURE),
    _manifest(
        "FMT-PPTX-002",
        "pptx",
        "PPTX unsafe container path",
        TestCategory.EMBEDDED_CONTENT,
        mutation_id="zip-slip",
        expected_findings=("zip-unsafe-path",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-XLSX-001", "xlsx", "XLSX baseline package", TestCategory.STRUCTURE),
    _manifest(
        "FMT-XLSX-002",
        "xlsx",
        "XLSX unsafe container path",
        TestCategory.EMBEDDED_CONTENT,
        mutation_id="zip-slip",
        expected_findings=("zip-unsafe-path",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-ODT-001", "odt", "ODT baseline package", TestCategory.STRUCTURE),
    _manifest(
        "FMT-ODT-002",
        "odt",
        "ODT unsafe container path",
        TestCategory.EMBEDDED_CONTENT,
        mutation_id="zip-slip",
        expected_findings=("zip-unsafe-path",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest(
        "FMT-ODT-003",
        "odt",
        "ODT macro-like part",
        TestCategory.ACTIVE_CONTENT,
        mutation_id="zip-macro",
        expected_findings=("macro",),
        expected_risk="high",
        safety=TestSafety.CONTROLLED,
    ),
    _manifest("FMT-ODS-001", "ods", "ODS baseline package", TestCategory.STRUCTURE),
    _manifest("FMT-ODP-001", "odp", "ODP baseline package", TestCategory.STRUCTURE),
    _manifest("FMT-EPUB-001", "epub", "EPUB baseline package", TestCategory.STRUCTURE),
    _manifest(
        "FMT-EPUB-002",
        "epub",
        "EPUB unsafe container path",
        TestCategory.EMBEDDED_CONTENT,
        mutation_id="zip-slip",
        expected_findings=("zip-unsafe-path",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-GZIP-001", "gzip", "GZIP baseline stream", TestCategory.STRUCTURE),
    _manifest(
        "FMT-GZIP-002",
        "gzip",
        "GZIP CRC corruption",
        TestCategory.MALFORMED,
        mutation_id="gzip-corrupt-crc",
        expected_findings=("gzip-crc",),
        expected_valid=False,
        safety=TestSafety.MALFORMED,
    ),
    _manifest(
        "FMT-GZIP-003",
        "gzip",
        "GZIP trailing data",
        TestCategory.MALFORMED,
        mutation_id="gzip-trailing",
        expected_findings=("gzip-trailing-data",),
        safety=TestSafety.MALFORMED,
    ),
    _manifest("FMT-TAR-001", "tar", "TAR baseline archive", TestCategory.STRUCTURE),
    _manifest(
        "FMT-TAR-002",
        "tar",
        "TAR traversal member",
        TestCategory.MALFORMED,
        mutation_id="tar-traversal",
        expected_findings=("tar-path-traversal",),
        safety=TestSafety.MALFORMED,
    ),
)

_REGISTRY = FormatTestRegistry()
_REGISTRY.register_many(FormatTest(manifest) for manifest in _MANIFESTS)


def get_format_test_registry() -> FormatTestRegistry:
    return _REGISTRY


def select_format_tests(
    test_ids: Iterable[str] = (),
    *,
    format_ids: Iterable[str] = (),
    category: str | TestCategory | None = None,
    all_tests: bool = False,
) -> tuple[FormatTest, ...]:
    return _REGISTRY.select(
        test_ids,
        format_ids=format_ids,
        category=category,
        all_tests=all_tests,
    )
