from __future__ import annotations

import importlib
import re
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from dochazard.formats.base import FormatAdapter, FormatInspectionError
from dochazard.formats.budget import InspectionTimeout
from dochazard.formats.detection import compare_signals, normalise_mime
from dochazard.formats.models import (
    DetectionResult,
    FormatInfo,
    InspectionLimits,
    InspectionReport,
    SignalComparison,
    normalise_extension,
)

__all__ = [
    "FormatRegistry",
    "FormatRegistryError",
    "UnknownFormatError",
    "detect_format",
    "get_registry",
    "inspect_bytes",
    "inspect_file",
    "register_adapter",
]

_FORMAT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_ADAPTER_MODULES = (
    "dochazard.formats.pdf",
    "dochazard.formats.images",
    "dochazard.formats.text",
    "dochazard.formats.office",
    "dochazard.formats.archives",
)


class FormatRegistryError(ValueError):
    pass


class UnknownFormatError(FormatInspectionError):
    pass


class FormatRegistry:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._adapters: dict[str, FormatAdapter] = {}
        self._clock = clock

    def register(self, adapter: FormatAdapter) -> None:
        format_id = getattr(adapter, "format_id", "")
        if not isinstance(format_id, str) or not _FORMAT_ID_RE.fullmatch(format_id):
            raise FormatRegistryError(f"invalid format id: {format_id!r}")
        if not isinstance(getattr(adapter, "name", None), str) or not adapter.name:
            raise FormatRegistryError(f"format {format_id} needs a name")
        if not isinstance(adapter.extensions, tuple) or not adapter.extensions:
            raise FormatRegistryError(f"format {format_id} needs extensions")
        if not isinstance(adapter.mime_types, tuple) or not adapter.mime_types:
            raise FormatRegistryError(f"format {format_id} needs media types")
        if not isinstance(adapter.capabilities, frozenset) or not adapter.capabilities:
            raise FormatRegistryError(f"format {format_id} needs capabilities")
        if not callable(getattr(adapter, "sniff", None)):
            raise FormatRegistryError(f"format {format_id} needs a sniff method")
        if not callable(getattr(adapter, "inspect", None)):
            raise FormatRegistryError(f"format {format_id} needs an inspect method")
        if format_id in self._adapters:
            raise FormatRegistryError(f"duplicate format id: {format_id}")
        self._adapters[format_id] = adapter

    def register_many(self, adapters: Iterable[FormatAdapter]) -> None:
        for adapter in adapters:
            self.register(adapter)

    def get(self, format_id: str) -> FormatAdapter:
        adapter = self._adapters.get(format_id)
        if adapter is None:
            raise UnknownFormatError(f"unknown format id: {format_id}")
        return adapter

    def all(self) -> tuple[FormatAdapter, ...]:
        return tuple(self._adapters[key] for key in sorted(self._adapters))

    def by_extension(self, extension: str) -> tuple[FormatAdapter, ...]:
        normalised = normalise_extension(extension)
        return tuple(adapter for adapter in self.all() if normalised in adapter.extensions)

    def by_mime(self, mime_type: str) -> tuple[FormatAdapter, ...]:
        normalised = normalise_mime(mime_type)
        return tuple(adapter for adapter in self.all() if normalised in adapter.mime_types)

    def detect(self, data: bytes) -> DetectionResult | None:
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("data must be bytes")
        payload = bytes(data)
        if not payload:
            return None
        best: tuple[int, str, FormatAdapter] | None = None
        for adapter in self.all():
            try:
                confidence = int(adapter.sniff(payload))
            except (ValueError, TypeError, OSError):
                confidence = 0
            if confidence <= 0:
                continue
            candidate = (min(confidence, 100), adapter.format_id, adapter)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        if best is None:
            return None
        confidence, _, adapter = best
        return DetectionResult(
            format_id=adapter.format_id,
            name=adapter.name,
            confidence=confidence,
            evidence=f"{adapter.name} signature",
        )

    def compare_signals(
        self,
        data: bytes,
        *,
        extension: str | None = None,
        declared_mime: str | None = None,
    ) -> SignalComparison:
        return compare_signals(
            self.detect(data),
            extension=extension,
            declared_mime=declared_mime,
        )

    def inspect(
        self,
        data: bytes,
        *,
        format_id: str | None = None,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        payload = bytes(data) if isinstance(data, (bytes, bytearray)) else data
        if not isinstance(payload, bytes):
            raise TypeError("data must be bytes")
        selected: FormatAdapter | None = None
        if format_id is not None:
            selected = self.get(format_id)
        else:
            detected = self.detect(payload)
            if detected is not None:
                selected = self.get(detected.format_id)
        if selected is None:
            raise UnknownFormatError("content did not match a registered format")
        effective = limits or InspectionLimits()
        started = self._clock()
        report = selected.inspect(payload, limits=effective)
        elapsed = self._clock() - started
        if elapsed > effective.max_seconds:
            raise InspectionTimeout(
                f"{selected.format_id} inspection took {elapsed:.3f}s; "
                f"limit is {effective.max_seconds:.3f}s"
            )
        return report

    def detect_file(
        self, path: str | Path, *, max_bytes: int | None = None
    ) -> DetectionResult | None:
        return self.detect(_read_path(path, max_bytes))

    def inspect_file(
        self,
        path: str | Path,
        *,
        format_id: str | None = None,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        effective = limits or InspectionLimits()
        return self.inspect(
            _read_path(path, effective.max_bytes),
            format_id=format_id,
            limits=effective,
        )

    def summary(self) -> dict[str, Any]:
        return {
            "count": len(self._adapters),
            "formats": [adapter.info().to_dict() for adapter in self.all()],
        }


def _read_path(path: str | Path, max_bytes: int | None) -> bytes:
    target = Path(path)
    if max_bytes is not None and target.stat().st_size > max_bytes:
        raise FormatRegistryError(f"{target} exceeds the {max_bytes} byte limit")
    return target.read_bytes()


_REGISTRY = FormatRegistry()
_LOADED = False


def _load_adapters() -> None:
    global _LOADED
    if _LOADED:
        return
    for module_name in _ADAPTER_MODULES:
        module = importlib.import_module(module_name)
        adapters = getattr(module, "ADAPTERS", ())
        _REGISTRY.register_many(adapters)
    _LOADED = True


def get_registry() -> FormatRegistry:
    _load_adapters()
    return _REGISTRY


def register_adapter(adapter: FormatAdapter) -> FormatAdapter:
    _REGISTRY.register(adapter)
    return adapter


def detect_format(data: bytes) -> DetectionResult | None:
    return get_registry().detect(data)


def inspect_bytes(
    data: bytes,
    *,
    format_id: str | None = None,
    limits: InspectionLimits | None = None,
) -> InspectionReport:
    return get_registry().inspect(data, format_id=format_id, limits=limits)


def inspect_file(
    path: str | Path,
    *,
    format_id: str | None = None,
    limits: InspectionLimits | None = None,
) -> InspectionReport:
    return get_registry().inspect_file(path, format_id=format_id, limits=limits)


def format_infos() -> tuple[FormatInfo, ...]:
    return tuple(adapter.info() for adapter in get_registry().all())
