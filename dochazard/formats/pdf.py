from __future__ import annotations

from dochazard.core.validation import validate_pdf_bytes
from dochazard.formats.base import (
    BaseFormatAdapter,
    check_payload,
    report_for,
)
from dochazard.formats.models import (
    Finding,
    FormatCapability,
    InspectionLimits,
    InspectionReport,
    Severity,
)

__all__ = ["ADAPTERS", "PdfAdapter"]


class PdfAdapter(BaseFormatAdapter):
    format_id = "pdf"
    name = "PDF document"
    extensions = (".pdf",)
    mime_types = ("application/pdf",)
    capabilities = frozenset(
        {
            FormatCapability.DETECT,
            FormatCapability.INSPECT,
            FormatCapability.METADATA,
            FormatCapability.EMBEDDED_CONTENT,
            FormatCapability.TRANSFORM,
            FormatCapability.GENERATE,
        }
    )

    def sniff(self, data: bytes) -> int:
        return 100 if b"%PDF-" in data[:1024] else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        result = validate_pdf_bytes(payload, max_bytes=limits.max_bytes)
        findings = tuple(
            Finding(
                code=issue.code,
                message=issue.message,
                severity=Severity(issue.severity),
                location=(
                    f"object {issue.object_number}" if issue.object_number is not None else None
                ),
                details=(
                    {"object_number": issue.object_number}
                    if issue.object_number is not None
                    else {}
                ),
            )
            for issue in result.issues
        )
        metadata = {
            "version": result.version,
            "object_count": result.object_count,
            "valid": result.valid,
            "error_count": len(result.errors),
            "warning_count": len(result.warnings),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={
                "valid": result.valid,
                "issues": [issue.to_dict() for issue in result.issues],
            },
            findings=findings,
        )


ADAPTERS = (PdfAdapter(),)
