from __future__ import annotations

from dochazard.formats.base import (
    BaseFormatAdapter,
    FormatAdapter,
    FormatInspectionError,
)
from dochazard.formats.detection import (
    EXTENSION_FORMATS,
    MIME_FORMATS,
    classify_target,
    compare_signals,
    magic_format,
    mime_for_extension,
    signals_for_path,
)
from dochazard.formats.models import (
    ContainerEntry,
    DetectionResult,
    Finding,
    FormatCapability,
    FormatInfo,
    InspectionLimits,
    InspectionReport,
    Severity,
    SignalComparison,
    normalise_extension,
)
from dochazard.formats.registry import (
    FormatRegistry,
    FormatRegistryError,
    UnknownFormatError,
    detect_format,
    get_registry,
    inspect_bytes,
    inspect_file,
    register_adapter,
)

__all__ = [
    "EXTENSION_FORMATS",
    "MIME_FORMATS",
    "BaseFormatAdapter",
    "ContainerEntry",
    "DetectionResult",
    "Finding",
    "FormatAdapter",
    "FormatCapability",
    "FormatInfo",
    "FormatInspectionError",
    "FormatRegistry",
    "FormatRegistryError",
    "InspectionLimits",
    "InspectionReport",
    "Severity",
    "SignalComparison",
    "UnknownFormatError",
    "classify_target",
    "compare_signals",
    "detect_format",
    "get_registry",
    "inspect_bytes",
    "inspect_file",
    "magic_format",
    "mime_for_extension",
    "normalise_extension",
    "register_adapter",
    "signals_for_path",
]
