from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from dochazard.core.loader import LoadedPdf

__all__ = [
    "ExternalInteraction",
    "FeatureValidator",
    "Generator",
    "Module",
    "ModuleCategory",
    "ModuleCheck",
    "ModuleContext",
    "ModuleManifest",
    "SafetyClassification",
]

_MODULE_ID_RE = re.compile(r"^PDF-[A-Z][A-Z0-9]*-[0-9]{3}$")


class ModuleCategory(StrEnum):
    ACTIONS = "actions"
    ANNOTATIONS = "annotations"
    JAVASCRIPT = "javascript"
    FORMS = "forms"
    EMBEDDED_CONTENT = "embedded-content"
    METADATA = "metadata"


class SafetyClassification(StrEnum):
    PASSIVE = "passive"
    CONTROLLED = "controlled"
    EXTERNAL_INTERACTION = "external-interaction"
    MALFORMED_FEATURE = "malformed-feature"


class ExternalInteraction(StrEnum):
    NONE = "none"
    OPTIONAL = "optional"
    REQUIRED_WHEN_OPENED = "required-when-opened"


@dataclass(frozen=True, slots=True)
class ModuleManifest:
    id: str
    name: str
    description: str
    category: ModuleCategory
    target_feature: str
    expected_document_behavior: str
    expected_security_behavior: str
    safety_classification: SafetyClassification
    external_interaction: ExternalInteraction = ExternalInteraction.NONE
    required_configuration: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    version: str = "0.3.0"
    expected_structurally_valid: bool = True
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _MODULE_ID_RE.fullmatch(self.id):
            raise ValueError(f"invalid module id: {self.id!r}")
        for field_name in (
            "name",
            "description",
            "target_feature",
            "expected_document_behavior",
            "expected_security_behavior",
            "version",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if not isinstance(self.category, ModuleCategory):
            raise TypeError("category must be a ModuleCategory")
        if not isinstance(self.safety_classification, SafetyClassification):
            raise TypeError("safety_classification must be a SafetyClassification")
        if not isinstance(self.external_interaction, ExternalInteraction):
            raise TypeError("external_interaction must be an ExternalInteraction")
        if not isinstance(self.expected_structurally_valid, bool):
            raise TypeError("expected_structurally_valid must be a bool")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": str(self.category),
            "target_feature": self.target_feature,
            "expected_document_behavior": self.expected_document_behavior,
            "expected_security_behavior": self.expected_security_behavior,
            "safety_classification": str(self.safety_classification),
            "external_interaction": str(self.external_interaction),
            "required_configuration": list(self.required_configuration),
            "references": list(self.references),
            "tags": list(self.tags),
            "version": self.version,
            "expected_structurally_valid": self.expected_structurally_valid,
            "notes": list(self.notes),
        }


@dataclass(frozen=True, slots=True)
class ModuleContext:
    seed: int = 0
    external_target: str | None = None
    title: str | None = None
    text: str | None = None
    parameters: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("seed must be a non-negative integer")
        if self.external_target is not None and not isinstance(self.external_target, str):
            raise TypeError("external_target must be a string or None")


@dataclass(frozen=True, slots=True)
class ModuleCheck:
    code: str
    message: str
    passed: bool
    severity: str = "error"

    def __post_init__(self) -> None:
        if not self.code or not self.message:
            raise ValueError("module checks need a code and message")
        if self.severity not in {"error", "warning"}:
            raise ValueError("severity must be 'error' or 'warning'")

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "passed": self.passed,
            "severity": self.severity,
        }


Generator = Callable[[ModuleContext], bytes]
FeatureValidator = Callable[[LoadedPdf], tuple[ModuleCheck, ...]]


@dataclass(frozen=True, slots=True)
class Module:
    manifest: ModuleManifest
    generate: Generator
    validate_features: FeatureValidator

    def __post_init__(self) -> None:
        if not callable(self.generate):
            raise TypeError("generate must be callable")
        if not callable(self.validate_features):
            raise TypeError("validate_features must be callable")

    @property
    def id(self) -> str:
        return self.manifest.id

    @property
    def category(self) -> ModuleCategory:
        return self.manifest.category

    def build(self, context: ModuleContext | None = None) -> bytes:
        return self.generate(context or ModuleContext())

    def to_dict(self) -> dict[str, Any]:
        return self.manifest.to_dict()
