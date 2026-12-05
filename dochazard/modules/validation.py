from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dochazard.core.loader import PdfLoadError, load_pdf
from dochazard.core.validation import ValidationResult, validate_pdf_bytes
from dochazard.modules.manifest import Module, ModuleCheck

__all__ = ["ModuleValidationResult", "validate_module_artifact"]


@dataclass(frozen=True, slots=True)
class ModuleValidationResult:
    module_id: str
    valid: bool
    expected_structurally_valid: bool
    structural: ValidationResult
    checks: tuple[ModuleCheck, ...]

    @property
    def errors(self) -> tuple[ModuleCheck, ...]:
        return tuple(
            check for check in self.checks if not check.passed and check.severity == "error"
        )

    @property
    def warnings(self) -> tuple[ModuleCheck, ...]:
        return tuple(
            check for check in self.checks if not check.passed and check.severity == "warning"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "valid": self.valid,
            "expected_structurally_valid": self.expected_structurally_valid,
            "structural": self.structural.to_dict(),
            "checks": [check.to_dict() for check in self.checks],
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
        }


def validate_module_artifact(
    module: Module,
    data: bytes,
    *,
    max_bytes: int = 50 * 1024 * 1024,
) -> ModuleValidationResult:
    structural = validate_pdf_bytes(data, max_bytes=max_bytes)
    checks: list[ModuleCheck] = []
    try:
        loaded = load_pdf(data, max_bytes=max_bytes)
    except PdfLoadError as exc:
        checks.append(
            ModuleCheck(
                code="module-load-error",
                message=str(exc),
                passed=False,
            )
        )
    else:
        checks.extend(module.validate_features(loaded))

    valid = structural.valid and not any(
        check.severity == "error" and not check.passed for check in checks
    )
    return ModuleValidationResult(
        module_id=module.id,
        valid=valid,
        expected_structurally_valid=module.manifest.expected_structurally_valid,
        structural=structural,
        checks=tuple(checks),
    )
