from __future__ import annotations

import pytest

from dochazard.formats import detect_format, inspect_bytes
from dochazard.formats.text import decode_text


def codes(payload: bytes, format_id: str | None = None) -> set[str]:
    return {finding.code for finding in inspect_bytes(payload, format_id=format_id).findings}


def test_plain_text_metadata() -> None:
    report = inspect_bytes(b"alpha\nbeta\r\ngamma\n")
    assert report.format_id == "txt"
    assert report.metadata["encoding"] == "utf-8"
    assert report.metadata["lines"] == 3
    assert report.metadata["characters"] == len("alpha\nbeta\r\ngamma\n")
    assert report.metadata["line_endings"]["lf"] == 2
    assert report.metadata["line_endings"]["crlf"] == 1
    assert "txt-mixed-line-endings" in {finding.code for finding in report.findings}
    assert report.valid


def test_text_encoding_detection() -> None:
    assert decode_text(b"hello").encoding == "utf-8"
    assert decode_text(b"caf\xe9\n").encoding == "cp1252"
    assert decode_text(b"caf\xe9\n").text == "café\n"
    assert decode_text(b"\xef\xbb\xbfhello").bom
    assert decode_text(b"\xef\xbb\xbfhello").text == "hello"
    assert decode_text(b"\xff\xfeh\x00i\x00").encoding == "utf-16-le"
    assert decode_text(b"\xfe\xff\x00h\x00i").encoding == "utf-16-be"
    assert decode_text(b"\xff\xfe\x00\x00h\x00\x00\x00").encoding == "utf-32-le"


def test_text_truncation_at_limit() -> None:
    from dochazard.formats.models import InspectionLimits

    report = inspect_bytes(b"x" * 100, format_id="txt", limits=InspectionLimits(max_text_bytes=10))
    assert "txt-truncated" in {finding.code for finding in report.findings}
    assert report.metadata["characters"] == 10


def test_binary_text_payload_is_flagged() -> None:
    report = inspect_bytes(b"\x00\x01\x02\x03" * 32, format_id="txt")
    assert "txt-binary" in {finding.code for finding in report.findings}
    assert not report.valid


def test_text_with_nul_bytes_is_flagged() -> None:
    report = inspect_bytes(b"hello\x00world", format_id="txt")
    assert "txt-null-byte" in {finding.code for finding in report.findings}


def test_markdown_detection_and_links() -> None:
    payload = (
        b"# Title\n\n"
        b"[external](https://example.invalid/page)\n"
        b"[active](javascript:alert(1))\n"
        b"![image](picture.png)\n"
        b"<mailto:user@example.invalid>\n"
    )
    report = inspect_bytes(payload)
    assert report.format_id == "markdown"
    assert report.metadata["headings"] == 1
    assert report.metadata["links"] == 4
    assert report.metadata["images"] == 1
    assert report.metadata["external_urls"] == 1
    assert report.metadata["javascript_urls"] == 1
    links = report.structure["links"]
    assert {link["kind"] for link in links} >= {
        "external",
        "javascript",
        "relative",
        "mailto",
    }
    assert {"markdown-active-url", "markdown-external-url"} <= {
        finding.code for finding in report.findings
    }


def test_markdown_code_fences_are_ignored_for_links() -> None:
    payload = b"# Title\n\n```\n[bad](javascript:alert(1))\n```\n\n[ok](https://example.invalid)\n"
    report = inspect_bytes(payload)
    assert report.metadata["javascript_urls"] == 0
    assert report.metadata["code_fences"] == 1


def test_markdown_raw_html_is_reported() -> None:
    payload = b"# Title\n\n<div onclick='x()'>raw</div>\n<script>alert(1)</script>\n"
    findings = codes(payload, format_id="markdown")
    assert "markdown-raw-html" in findings
    assert "markdown-script" in findings


def test_html_structure_active_content_and_links() -> None:
    payload = (
        b"<!doctype html><html><head><title>Sample</title>"
        b"<meta http-equiv='refresh' content='0;url=https://example.invalid'>"
        b"</head><body onload='boot()'>"
        b"<script>alert(1)</script>"
        b"<iframe src='https://example.invalid/frame'></iframe>"
        b"<form action='javascript:alert(1)'></form>"
        b"<base href='https://example.invalid/'>"
        b"<a href='/local'>local</a>"
        b"</body></html>"
    )
    report = inspect_bytes(payload)
    assert report.format_id == "html"
    assert report.metadata["doctype"] == "doctype html"
    assert report.metadata["title"] == "Sample"
    assert report.metadata["scripts"] == 1
    assert report.metadata["iframes"] == 1
    assert report.metadata["forms"] == 1
    assert report.metadata["event_handlers"] == ["body.onload"]
    assert report.metadata["meta_refresh"] == "0;url=https://example.invalid"
    findings = {finding.code for finding in report.findings}
    assert {
        "html-script",
        "html-iframe",
        "html-event-handlers",
        "html-meta-refresh",
        "html-active-form",
        "html-external-base",
    } <= findings


def test_html_active_style_and_objects() -> None:
    payload = (
        b"<html><body><div style='background:url(javascript:alert(1))'>x</div>"
        b"<object data='https://example.invalid/x'></object>"
        b"<embed src='https://example.invalid/y'></body></html>"
    )
    findings = {finding.code for finding in inspect_bytes(payload).findings}
    assert "html-active-style" in findings
    assert "html-object" in findings
    assert "html-embed" in findings


def test_xml_metadata_and_structure() -> None:
    payload = (
        b"<?xml version='1.0' encoding='UTF-8'?>"
        b"<root xmlns='urn:test' id='1'><child>text</child><child/></root>"
    )
    report = inspect_bytes(payload)
    assert report.format_id == "xml"
    assert report.metadata["root"] == "root"
    assert report.metadata["version"] == "1.0"
    assert report.metadata["encoding"] == "UTF-8"
    assert report.metadata["element_count"] == 3
    assert report.metadata["max_depth"] == 2
    assert report.metadata["attribute_count"] == 1
    assert report.structure["well_formed"] is True
    assert report.valid


def test_xml_malformed_is_an_error() -> None:
    report = inspect_bytes(b"<root><child></root>", format_id="xml")
    assert not report.detected
    assert "xml-malformed" in {finding.code for finding in report.findings}


def test_xml_doctype_entities_and_external_entities() -> None:
    payload = (
        b"<?xml version='1.0'?>"
        b"<!DOCTYPE root [<!ENTITY internal 'value'>"
        b"<!ENTITY external SYSTEM 'file:///etc/passwd'>]>"
        b"<root>&internal;</root>"
    )
    report = inspect_bytes(payload, format_id="xml")
    assert report.metadata["doctype"] == "root"
    assert "internal" in report.metadata["entity_names"]
    assert report.metadata["external_entities"] >= 1
    findings = {finding.code for finding in report.findings}
    assert "xml-doctype" in findings
    assert "xml-internal-subset" in findings
    assert "xml-entities" in findings
    assert "xml-external-entity" in findings


def test_xml_depth_limit() -> None:
    from dochazard.formats.models import InspectionLimits

    payload = b"<a><b><c><d/></c></b></a>"
    report = inspect_bytes(payload, format_id="xml", limits=InspectionLimits(max_depth=2))
    assert "xml-malformed" in {finding.code for finding in report.findings}


def test_svg_active_content_and_references() -> None:
    payload = (
        b"<svg xmlns='http://www.w3.org/2000/svg' xmlns:xlink='http://www.w3.org/1999/xlink' "
        b"width='10' height='20' viewBox='0 0 10 20'>"
        b"<script>alert(1)</script>"
        b"<foreignObject><div>html</div></foreignObject>"
        b"<rect onclick='x()'/>"
        b"<image xlink:href='https://example.invalid/pic.png'/>"
        b"<use xlink:href='#shape'/>"
        b"<style>@import url(https://example.invalid/a.css);</style>"
        b"</svg>"
    )
    report = inspect_bytes(payload)
    assert report.format_id == "svg"
    assert report.metadata["root"] == "svg"
    assert report.metadata["width"] == "10"
    assert report.metadata["height"] == "20"
    assert report.metadata["view_box"] == "0 0 10 20"
    assert report.metadata["scripts"] == 1
    assert report.metadata["foreign_objects"] == 1
    assert report.metadata["event_handlers"] == ["rect.onclick"]
    assert report.metadata["external_references"] == 1
    findings = {finding.code for finding in report.findings}
    assert {
        "svg-script",
        "svg-foreign-object",
        "svg-event-handlers",
        "svg-active-style",
        "svg-external-url",
    } <= findings


def test_svg_with_wrong_root_is_flagged() -> None:
    report = inspect_bytes(b"<?xml version='1.0'?><root><svg/></root>", format_id="svg")
    assert "svg-root" in {finding.code for finding in report.findings}


def test_rtf_metadata_and_active_fields() -> None:
    payload = (
        b"{\\rtf1\\ansi{\\object\\objemb{\\*\\objclass Word.Document}}"
        b'{\\field{\\*\\fldinst HYPERLINK "https://example.invalid"}}}'
    )
    report = inspect_bytes(payload)
    assert report.format_id == "rtf"
    assert report.metadata["objects"] == 1
    assert report.metadata["fields"] == 1
    assert report.metadata["external_reference"] is True
    assert report.metadata["active_field"] is True
    findings = {finding.code for finding in report.findings}
    assert {"rtf-embedded-object", "rtf-active-field", "rtf-external-reference"} <= findings


def test_rtf_unbalanced_braces_are_errors() -> None:
    report = inspect_bytes(b"{\\rtf1\\ansi hello", format_id="rtf")
    assert "rtf-unbalanced" in {finding.code for finding in report.findings}
    assert not report.valid


def test_rtf_binary_data_and_pictures() -> None:
    payload = b"{\\rtf1\\ansi{\\pict\\pngblip\\bin5 hello}{\\*\\htmltag <b>x</b>}}"
    report = inspect_bytes(payload, format_id="rtf")
    assert report.metadata["binary_bytes"] == 5
    assert report.metadata["pictures"] == 1
    findings = {finding.code for finding in report.findings}
    assert {"rtf-binary-data", "rtf-picture", "rtf-html"} <= findings


def test_rtf_depth_limit() -> None:
    from dochazard.formats.models import InspectionLimits

    payload = b"{\\rtf1" + b"{" * 10 + b"x" + b"}" * 10 + b"}"
    report = inspect_bytes(payload, format_id="rtf", limits=InspectionLimits(max_depth=2))
    assert "rtf-depth-limit" in {finding.code for finding in report.findings}


def test_markdown_and_text_sniffing_is_distinct() -> None:
    assert detect_format(b"# Heading\n\n- item\n").format_id == "markdown"
    plain = detect_format(b"just some words\nand more words\n")
    assert plain is not None
    assert plain.format_id == "txt"


@pytest.mark.parametrize("payload", [b"\x00\x01binary", b"\x89PNG\r\n\x1a\n"])
def test_text_adapter_does_not_claim_binary(payload: bytes) -> None:
    assert detect_format(payload) is None or detect_format(payload).format_id != "txt"
