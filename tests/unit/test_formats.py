from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.formats import (
    BaseFormatAdapter,
    FormatAdapter,
    FormatCapability,
    FormatInspectionError,
    FormatRegistry,
    FormatRegistryError,
    InspectionLimits,
    UnknownFormatError,
    compare_signals,
    detect_format,
    get_registry,
    inspect_bytes,
    inspect_file,
    magic_format,
    mime_for_extension,
    normalise_extension,
    register_adapter,
    signals_for_path,
)
from dochazard.formats.models import FormatInfo
from tests.unit import format_factories as factories


def test_registry_discovers_all_adapters() -> None:
    registry = get_registry()
    identifiers = [adapter.format_id for adapter in registry.all()]
    assert len(identifiers) == 22
    assert identifiers == sorted(identifiers)
    assert "pdf" in identifiers
    assert "docx" in identifiers
    assert "gzip" in identifiers


def test_every_adapter_declares_capabilities_and_signals() -> None:
    for adapter in get_registry().all():
        assert isinstance(adapter, FormatAdapter)
        assert adapter.extensions
        assert adapter.mime_types
        assert FormatCapability.DETECT in adapter.capabilities
        assert FormatCapability.INSPECT in adapter.capabilities
        info = adapter.info()
        assert isinstance(info, FormatInfo)
        assert info.format_id == adapter.format_id
        assert info.capabilities


def test_summary_reports_each_format() -> None:
    summary = get_registry().summary()
    assert summary["count"] == len(summary["formats"])
    assert {entry["format_id"] for entry in summary["formats"]} == {
        adapter.format_id for adapter in get_registry().all()
    }


@pytest.mark.parametrize(
    ("expected", "payload"),
    [
        ("pdf", b"%PDF-1.4\n%%EOF\n"),
        ("png", factories.make_png()),
        ("jpeg", factories.make_jpeg()),
        ("gif", factories.make_gif()),
        ("webp", factories.make_webp()),
        ("tiff", factories.make_tiff()),
        ("bmp", factories.make_bmp()),
        ("txt", b"plain text payload\n"),
        ("markdown", b"# Heading\n\n[link](https://example.invalid)\n"),
        (
            "html",
            b"<!doctype html><html><body><a href='x'>x</a></body></html>",
        ),
        ("xml", b"<?xml version='1.0'?><root><child/></root>"),
        ("svg", b"<svg xmlns='http://www.w3.org/2000/svg'><rect/></svg>"),
        ("rtf", b"{\\rtf1\\ansi hello}"),
        ("docx", factories.make_docx()),
        ("pptx", factories.make_pptx()),
        ("xlsx", factories.make_xlsx()),
        ("odt", factories.make_odf("odt")),
        ("ods", factories.make_odf("ods")),
        ("odp", factories.make_odf("odp")),
        ("epub", factories.make_epub()),
        ("gzip", factories.make_gzip(b"payload")),
        ("tar", factories.make_tar([("file.txt", b"payload")])),
    ],
)
def test_detection_identifies_each_format(expected: str, payload: bytes) -> None:
    result = detect_format(payload)
    assert result is not None
    assert result.format_id == expected
    assert 0 < result.confidence <= 100


def test_detection_returns_none_for_unknown_content() -> None:
    assert detect_format(b"\x01\x02\x03\x04") is None


def test_detection_prefers_specific_zip_packages() -> None:
    assert detect_format(factories.make_docx()).format_id == "docx"
    assert detect_format(factories.make_xlsx()).format_id == "xlsx"
    assert detect_format(factories.make_epub()).format_id == "epub"


def test_magic_format_recognises_nested_payloads() -> None:
    assert magic_format(factories.make_png()) == "png"
    assert magic_format(factories.make_gzip(b"x")) == "gzip"
    assert magic_format(factories.make_tar([("a", b"b")])) == "tar"
    assert magic_format(factories.make_docx()) == "zip"
    assert magic_format(b"ordinary text") is None


def test_extension_and_mime_signals_agree() -> None:
    comparison = get_registry().compare_signals(
        factories.make_png(), extension="png", declared_mime="image/png"
    )
    assert comparison.detected_format == "png"
    assert comparison.extension == ".png"
    assert comparison.extension_formats == ("png",)
    assert comparison.mime_formats == ("png",)
    assert comparison.extension_matches is True
    assert comparison.mime_matches is True
    assert comparison.consistent


def test_extension_and_mime_mismatch_are_reported() -> None:
    comparison = get_registry().compare_signals(
        factories.make_png(), extension=".jpg", declared_mime="image/jpeg"
    )
    assert comparison.detected_format == "png"
    assert comparison.extension_matches is False
    assert comparison.mime_matches is False
    codes = {finding.code for finding in comparison.findings}
    assert {"extension-mismatch", "mime-mismatch"} <= codes
    assert not comparison.consistent


def test_extension_mime_disagreement_is_reported() -> None:
    comparison = compare_signals(
        None, extension=".png", declared_mime="application/pdf"
    )
    codes = {finding.code for finding in comparison.findings}
    assert "extension-mime-disagreement" in codes
    assert "unknown-format" in codes


def test_unknown_extension_and_mime_are_reported() -> None:
    comparison = compare_signals(
        None, extension=".weird", declared_mime="application/x-weird"
    )
    codes = {finding.code for finding in comparison.findings}
    assert {"unknown-extension", "unknown-mime"} <= codes


def test_missing_extension_is_informational() -> None:
    comparison = compare_signals(factories.make_png(), declared_mime="image/png")
    assert comparison.extension_matches is None
    assert any(finding.code == "no-extension" for finding in comparison.findings)


def test_helper_functions_normalise_signals() -> None:
    assert normalise_extension("PNG") == ".png"
    assert normalise_extension(".PNG") == ".png"
    assert normalise_extension("") is None
    assert mime_for_extension("jpg") == "image/jpeg"
    assert signals_for_path(Path("image.JPEG")) == (".jpeg", "image/jpeg")


def test_inspect_uses_detection_and_reports_metadata() -> None:
    report = inspect_bytes(factories.make_png())
    assert report.format_id == "png"
    assert report.detected
    assert report.metadata["width"] == 2
    assert report.sha256
    assert report.valid


def test_inspect_honours_explicit_format() -> None:
    report = inspect_bytes(b"# Heading\n\n[link](https://example.invalid)\n", format_id="txt")
    assert report.format_id == "txt"
    assert report.metadata["lines"] >= 1


def test_inspect_raises_for_unknown_format() -> None:
    with pytest.raises(UnknownFormatError):
        inspect_bytes(b"\x01\x02\x03")
    with pytest.raises(UnknownFormatError):
        inspect_bytes(b"payload", format_id="missing")


def test_inspect_rejects_empty_payload() -> None:
    with pytest.raises(FormatInspectionError):
        inspect_bytes(b"", format_id="txt")


def test_inspect_file_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "sample.png"
    path.write_bytes(factories.make_png())
    assert get_registry().detect_file(path).format_id == "png"
    report = inspect_file(path)
    assert report.format_id == "png"
    assert report.byte_length == path.stat().st_size


def test_inspect_file_respects_byte_limit(tmp_path: Path) -> None:
    path = tmp_path / "sample.png"
    path.write_bytes(factories.make_png())
    limits = InspectionLimits(max_bytes=8)
    with pytest.raises(FormatRegistryError):
        get_registry().inspect_file(path, limits=limits)
    with pytest.raises(FormatRegistryError):
        get_registry().detect_file(path, max_bytes=8)


def test_inspection_limits_validate_fields() -> None:
    with pytest.raises(ValueError):
        InspectionLimits(max_bytes=0)
    with pytest.raises(ValueError):
        InspectionLimits(max_depth=-1)
    with pytest.raises(ValueError):
        InspectionLimits(max_entries=0)


def test_payload_limit_is_enforced() -> None:
    with pytest.raises(FormatInspectionError):
        inspect_bytes(b"payload", format_id="txt", limits=InspectionLimits(max_bytes=2))


class _DummyAdapter(BaseFormatAdapter):
    format_id = "dummy"
    name = "Dummy format"
    extensions = (".dummy",)
    mime_types = ("application/x-dummy",)
    capabilities = frozenset({FormatCapability.DETECT, FormatCapability.INSPECT})

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith(b"DUMMY") else 0

    def inspect(self, data: bytes, *, limits: InspectionLimits | None = None):
        from dochazard.formats.base import check_payload, report_for

        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        return report_for(self, payload, detected=True, metadata={"bytes": len(payload)})


def test_registry_accepts_custom_adapters() -> None:
    registry = FormatRegistry()
    adapter = _DummyAdapter()
    registry.register(adapter)
    assert registry.get("dummy") is adapter
    assert registry.detect(b"DUMMY payload").format_id == "dummy"
    assert registry.by_extension(".dummy") == (adapter,)
    assert registry.by_mime("application/x-dummy") == (adapter,)
    assert registry.inspect(b"DUMMY payload").metadata["bytes"] == 13


def test_registry_rejects_invalid_and_duplicate_adapters() -> None:
    registry = FormatRegistry()
    registry.register(_DummyAdapter())
    with pytest.raises(FormatRegistryError):
        registry.register(_DummyAdapter())

    class _BadId(_DummyAdapter):
        format_id = "Bad Id"

    with pytest.raises(FormatRegistryError):
        registry.register(_BadId())

    class _NoExtensions(_DummyAdapter):
        format_id = "no-extension"
        extensions = ()

    with pytest.raises(FormatRegistryError):
        registry.register(_NoExtensions())


def test_register_adapter_helper_returns_adapter() -> None:
    class _HelperAdapter(BaseFormatAdapter):
        format_id = "helper"
        name = "Helper"
        extensions = (".helper",)
        mime_types = ("application/x-helper",)
        capabilities = frozenset({FormatCapability.DETECT, FormatCapability.INSPECT})

        def sniff(self, data: bytes) -> int:
            return 0

    adapter = _HelperAdapter()
    assert register_adapter(adapter) is adapter
    assert get_registry().get("helper") is adapter
