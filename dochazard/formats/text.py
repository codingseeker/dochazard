from __future__ import annotations

import codecs
import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser

from dochazard.formats.base import (
    BaseFormatAdapter,
    check_payload,
    error,
    info,
    report_for,
    warning,
)
from dochazard.formats.detection import classify_target as _classify_target
from dochazard.formats.models import (
    Finding,
    FormatCapability,
    InspectionLimits,
    InspectionReport,
)
from dochazard.formats.xmlutil import attribute, local_name, parse_xml

__all__ = [
    "ADAPTERS",
    "HtmlAdapter",
    "MarkdownAdapter",
    "RtfAdapter",
    "SvgAdapter",
    "TextAdapter",
    "XmlAdapter",
    "decode_text",
]

_TEXT_CAPABILITIES = frozenset(
    {
        FormatCapability.DETECT,
        FormatCapability.INSPECT,
        FormatCapability.METADATA,
    }
)
_ACTIVE_CAPABILITIES = _TEXT_CAPABILITIES | frozenset({FormatCapability.ACTIVE_CONTENT})

_URL_RE = re.compile(r"(?i)\b(?:https?|file|ftp)://[^\s<>\"']+")
_MARKDOWN_LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)\s]+)(?:\s+[^)]*)?\)")
_MARKDOWN_REFERENCE_RE = re.compile(r"^\s*\[([^\]]+)\]:\s*(\S+)", re.MULTILINE)
_MARKDOWN_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+\S", re.MULTILINE)
_MARKDOWN_FENCE_RE = re.compile(r"^\s*(```|~~~)", re.MULTILINE)
_MARKDOWN_AUTOLINK_RE = re.compile(r"<((?:https?|ftp|mailto):[^>\s]+)>", re.IGNORECASE)
_MARKDOWN_RAW_HTML_RE = re.compile(r"</?[A-Za-z][^>\n]*>")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class DecodedText:
    text: str
    encoding: str
    bom: bool
    truncated: bool
    binary: bool


def _strip_bom(data: bytes) -> tuple[bytes, str | None, bool]:
    if data.startswith(codecs.BOM_UTF32_LE):
        return data[4:], "utf-32-le", True
    if data.startswith(codecs.BOM_UTF32_BE):
        return data[4:], "utf-32-be", True
    if data.startswith(codecs.BOM_UTF8):
        return data[3:], "utf-8", True
    if data.startswith(codecs.BOM_UTF16_LE):
        return data[2:], "utf-16-le", True
    if data.startswith(codecs.BOM_UTF16_BE):
        return data[2:], "utf-16-be", True
    return data, None, False


def _guess_utf16(data: bytes) -> str | None:
    sample = data[:4096]
    if len(sample) >= 4:
        even_nuls = sample[0::2].count(0)
        odd_nuls = sample[1::2].count(0)
        half = len(sample) // 2
        if half and odd_nuls / half > 0.6 and even_nuls / half < 0.1:
            return "utf-16-le"
        if half and even_nuls / half > 0.6 and odd_nuls / half < 0.1:
            return "utf-16-be"
    return None


def decode_text(data: bytes, limits: InspectionLimits | None = None) -> DecodedText:
    limits = limits or InspectionLimits()
    raw = bytes(data)
    truncated = len(raw) > limits.max_text_bytes
    payload, bom_encoding, bom = _strip_bom(raw[: limits.max_text_bytes])
    encoding = bom_encoding
    text: str | None = None
    if encoding is not None:
        try:
            text = payload.decode(encoding, "replace")
        except (LookupError, UnicodeDecodeError):
            text = None
    if text is None:
        utf16 = _guess_utf16(payload)
        if utf16 is not None:
            encoding = utf16
            try:
                text = payload.decode(utf16, "replace")
            except UnicodeDecodeError:
                text = None
    if text is None:
        for candidate in ("utf-8", "cp1252", "latin-1"):
            try:
                text = payload.decode(candidate)
            except UnicodeDecodeError:
                continue
            encoding = candidate
            break
    if text is None:
        encoding = "latin-1"
        text = payload.decode("latin-1", "replace")
    control = len(_CONTROL_RE.findall(text))
    binary = "\x00" in text and not (encoding or "").startswith("utf-16")
    if text and control / max(len(text), 1) > 0.10:
        binary = True
    return DecodedText(
        text=text,
        encoding=encoding or "latin-1",
        bom=bom,
        truncated=truncated,
        binary=binary,
    )


def _text_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    sample = data[:8192]
    printable = sum(
        1 for byte in sample if 0x20 <= byte < 0x7F or byte in {0x09, 0x0A, 0x0D} or byte >= 0x80
    )
    return printable / len(sample)


def _binary_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    sample = data[:8192]
    control = sum(1 for byte in sample if byte < 0x09 or 0x0E <= byte < 0x20)
    return control / len(sample)


def _decoded_prefix(data: bytes, limit: int = 1024) -> str:
    return decode_text(data).text.lstrip()[:limit].lower()


def _scheme_findings(
    items: list[dict[str, str]],
    *,
    location: str,
    code_prefix: str,
) -> list[Finding]:
    findings: list[Finding] = []
    dangerous = [item for item in items if item["kind"] in {"javascript", "data"}]
    external = [item for item in items if item["kind"] in {"external", "file"}]
    if dangerous:
        findings.append(
            warning(
                f"{code_prefix}-active-url",
                f"{len(dangerous)} active URL reference(s) found",
                location=location,
            )
        )
    if external:
        findings.append(
            info(
                f"{code_prefix}-external-url",
                f"{len(external)} external URL reference(s) found",
                location=location,
            )
        )
    return findings


class TextAdapter(BaseFormatAdapter):
    format_id = "txt"
    name = "Plain text"
    extensions = (".txt", ".text")
    mime_types = ("text/plain",)
    capabilities = _TEXT_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data:
            return 0
        stripped, _, _ = _strip_bom(data)
        prefix = stripped.lstrip()[:16].lower()
        if prefix.startswith(
            (
                b"%pdf-",
                b"{\\rtf",
                b"<!doctype html",
                b"<html",
                b"<?xml",
                b"<svg",
            )
        ):
            return 0
        if _binary_ratio(data) > 0.05:
            return 0
        ratio = _text_ratio(data)
        if ratio < 0.90:
            return 0
        decoded = decode_text(data)
        if decoded.binary:
            return 0
        markdown_score = _markdown_score(decoded.text)
        if markdown_score >= 25:
            return 10
        return 20

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        decoded = decode_text(payload, limits)
        findings: list[Finding] = []
        text = decoded.text
        lines = text.splitlines()
        line_endings = {
            "crlf": text.count("\r\n"),
            "lf": text.count("\n") - text.count("\r\n"),
            "cr": text.count("\r") - text.count("\r\n"),
        }
        if decoded.binary:
            findings.append(error("txt-binary", "payload contains binary or control characters"))
        if decoded.truncated:
            findings.append(warning("txt-truncated", "text was truncated at the inspection limit"))
        if "\x00" in text:
            findings.append(warning("txt-null-byte", "text contains NUL bytes"))
        if sum(1 for count in line_endings.values() if count) > 1:
            findings.append(info("txt-mixed-line-endings", "text mixes line-ending styles"))
        metadata = {
            "encoding": decoded.encoding,
            "bom": decoded.bom,
            "characters": len(text),
            "lines": len(lines),
            "bytes": len(payload),
            "non_ascii_characters": sum(1 for char in text if ord(char) > 127),
            "control_characters": len(_CONTROL_RE.findall(text)),
            "longest_line": max((len(line) for line in lines), default=0),
            "line_endings": line_endings,
            "urls": len(_URL_RE.findall(text)),
        }
        return report_for(
            self,
            payload,
            detected=not decoded.binary,
            metadata=metadata,
            findings=findings,
        )


def _markdown_score(text: str) -> int:
    score = 0
    if _MARKDOWN_HEADING_RE.search(text):
        score += 25
    if _MARKDOWN_FENCE_RE.search(text):
        score += 30
    if _MARKDOWN_LINK_RE.search(text):
        score += 30
    if _MARKDOWN_REFERENCE_RE.search(text):
        score += 25
    if _MARKDOWN_AUTOLINK_RE.search(text):
        score += 15
    if re.search(r"(?m)^\s*[-*+]\s+\S", text):
        score += 10
    if re.search(r"(?m)^\s*\d+\.\s+\S", text):
        score += 10
    if re.search(r"(?m)^>\s+\S", text):
        score += 10
    return min(score, 90)


class MarkdownAdapter(BaseFormatAdapter):
    format_id = "markdown"
    name = "Markdown document"
    extensions = (".md", ".markdown", ".mdown")
    mime_types = ("text/markdown", "text/x-markdown")
    capabilities = _ACTIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data or _binary_ratio(data) > 0.05:
            return 0
        decoded = decode_text(data)
        if decoded.binary:
            return 0
        score = _markdown_score(decoded.text)
        return score if score >= 25 else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        decoded = decode_text(payload, limits)
        findings: list[Finding] = []
        text = re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1\s*$", "", decoded.text)
        text = re.sub(r"`[^`\n]*`", "", text)
        links: list[dict[str, str]] = []
        for match in _MARKDOWN_LINK_RE.finditer(text):
            label, target = match.group(1), match.group(2)
            links.append(
                {
                    "text": label[:128],
                    "target": target[:512],
                    "kind": _classify_target(target),
                }
            )
        for match in _MARKDOWN_REFERENCE_RE.finditer(text):
            links.append(
                {
                    "text": match.group(1)[:128],
                    "target": match.group(2)[:512],
                    "kind": _classify_target(match.group(2)),
                }
            )
        for match in _MARKDOWN_AUTOLINK_RE.finditer(text):
            links.append(
                {
                    "text": match.group(1)[:128],
                    "target": match.group(1)[:512],
                    "kind": _classify_target(match.group(1)),
                }
            )
        links = links[:200]
        findings.extend(_scheme_findings(links, location="markdown", code_prefix="markdown"))
        raw_html = _MARKDOWN_RAW_HTML_RE.findall(text)
        if raw_html:
            findings.append(
                warning(
                    "markdown-raw-html",
                    f"{len(raw_html)} raw HTML tag(s) found in Markdown",
                )
            )
        if re.search(r"(?i)<script\b", text):
            findings.append(warning("markdown-script", "Markdown embeds a script element"))
        if decoded.binary:
            findings.append(error("markdown-binary", "payload contains binary content"))
        if decoded.truncated:
            findings.append(
                warning("markdown-truncated", "text was truncated at the inspection limit")
            )
        metadata = {
            "encoding": decoded.encoding,
            "characters": len(decoded.text),
            "lines": len(decoded.text.splitlines()),
            "links": len(links),
            "images": len(re.findall(r"!\[[^\]]*\]\([^)]+\)", text)),
            "raw_html_tags": len(raw_html),
            "headings": len(_MARKDOWN_HEADING_RE.findall(text)),
            "code_fences": len(_MARKDOWN_FENCE_RE.findall(decoded.text)) // 2,
            "javascript_urls": sum(1 for link in links if link["kind"] == "javascript"),
            "external_urls": sum(1 for link in links if link["kind"] == "external"),
        }
        return report_for(
            self,
            payload,
            detected=not decoded.binary,
            metadata=metadata,
            structure={"links": links},
            findings=findings,
        )


class _HtmlInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.counts: Counter[str] = Counter()
        self.links: list[dict[str, str]] = []
        self.event_handlers: list[str] = []
        self.style_active: list[str] = []
        self.doctype: str | None = None
        self.title: list[str] = []
        self.meta_refresh: str | None = None
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_decl(self, decl: str) -> None:
        self.doctype = decl[:256]

    def handle_data(self, data: str) -> None:
        if self._in_title and len(self.title) < 10:
            self.title.append(data.strip()[:256])

    def _record(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lowered = tag.lower()
        self.counts[lowered] += 1
        if lowered == "title":
            self._in_title = True
        values: dict[str, str] = {}
        for key, value in attrs:
            key_lower = key.lower()
            text = (value or "")[:1024]
            values[key_lower] = text
            if key_lower.startswith("on") and text:
                self.event_handlers.append(f"{lowered}.{key_lower}")
            if key_lower == "style" and re.search(
                r"(?i)(expression\s*\(|javascript:|url\s*\(\s*['\"]?https?:)",
                text,
            ):
                self.style_active.append(lowered)
        for key in ("href", "src", "action", "data", "poster", "formaction"):
            if values.get(key):
                self.links.append(
                    {
                        "tag": lowered,
                        "attribute": key,
                        "target": values[key][:512],
                        "kind": _classify_target(values[key]),
                    }
                )
        if lowered == "meta" and values.get("http-equiv", "").strip().lower() == "refresh":
            self.meta_refresh = values.get("content", "")[:256]


class HtmlAdapter(BaseFormatAdapter):
    format_id = "html"
    name = "HTML document"
    extensions = (".html", ".htm", ".xhtml")
    mime_types = ("text/html", "application/xhtml+xml")
    capabilities = _ACTIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data:
            return 0
        text = _decoded_prefix(data)
        if text.startswith("<!doctype html"):
            return 100
        if text.startswith("<html") or "<html" in text:
            return 95
        if text.startswith("<head") or text.startswith("<body"):
            return 80
        if re.search(r"<(?:script|div|p|a|table|form)\b", text):
            return 60
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        decoded = decode_text(payload, limits)
        inspector = _HtmlInspector()
        findings: list[Finding] = []
        parser_error: str | None = None
        try:
            inspector.feed(decoded.text)
            inspector.close()
        except Exception as exc:
            parser_error = str(exc)
            findings.append(error("html-parse-error", f"cannot parse HTML: {exc}"))
        links = inspector.links[:500]
        dangerous = [link for link in links if link["kind"] in {"javascript", "data"}]
        external = [link for link in links if link["kind"] in {"external", "file"}]
        if dangerous:
            findings.append(
                warning(
                    "html-active-url",
                    f"{len(dangerous)} active URL reference(s) found",
                )
            )
        if external:
            findings.append(
                info(
                    "html-external-resource",
                    f"{len(external)} external resource reference(s) found",
                )
            )
        if inspector.event_handlers:
            findings.append(
                warning(
                    "html-event-handlers",
                    f"{len(inspector.event_handlers)} inline event handler(s) found",
                )
            )
        if inspector.style_active:
            findings.append(
                warning(
                    "html-active-style",
                    f"{len(inspector.style_active)} style attribute(s) contain active content",
                )
            )
        for tag in ("script", "iframe", "object", "embed", "applet"):
            if inspector.counts.get(tag):
                findings.append(
                    warning(
                        f"html-{tag}",
                        f"{inspector.counts[tag]} <{tag}> element(s) found",
                    )
                )
        refresh = _meta_refresh(inspector)
        if refresh:
            findings.append(warning("html-meta-refresh", f"meta refresh targets {refresh[:256]}"))
        form_actions = [
            link
            for link in links
            if link["tag"] == "form" and link["kind"] in {"external", "javascript", "data"}
        ]
        if form_actions:
            findings.append(
                warning(
                    "html-active-form",
                    "form action uses an active or external target",
                )
            )
        base = [link for link in links if link["tag"] == "base"]
        if base and base[0]["kind"] == "external":
            findings.append(warning("html-external-base", "base element points to an external URL"))
        if decoded.binary:
            findings.append(error("html-binary", "payload contains binary content"))
        if decoded.truncated:
            findings.append(warning("html-truncated", "text was truncated at the inspection limit"))
        metadata = {
            "encoding": decoded.encoding,
            "doctype": inspector.doctype,
            "title": "".join(inspector.title)[:256] or None,
            "tags": dict(inspector.counts),
            "element_count": sum(inspector.counts.values()),
            "scripts": inspector.counts.get("script", 0),
            "iframes": inspector.counts.get("iframe", 0),
            "objects": inspector.counts.get("object", 0),
            "embeds": inspector.counts.get("embed", 0),
            "forms": inspector.counts.get("form", 0),
            "links": len(links),
            "event_handlers": inspector.event_handlers,
            "meta_refresh": refresh,
            "parse_error": parser_error,
        }
        return report_for(
            self,
            payload,
            detected=not decoded.binary,
            metadata=metadata,
            structure={"links": links},
            findings=findings,
        )


def _meta_refresh(inspector: _HtmlInspector) -> str | None:
    return inspector.meta_refresh


class XmlAdapter(BaseFormatAdapter):
    format_id = "xml"
    name = "XML document"
    extensions = (".xml",)
    mime_types = ("application/xml", "text/xml")
    capabilities = _TEXT_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data:
            return 0
        stripped, _, _ = _strip_bom(data)
        lowered = stripped.lstrip()[:1024].lower()
        if lowered.startswith((b"<!doctype html", b"<html")):
            return 0
        if lowered.startswith(b"<?xml"):
            if b"<svg" in lowered:
                return 0
            return 85
        if lowered.startswith(b"<svg"):
            return 0
        if lowered.startswith(b"<") and re.match(rb"<[A-Za-z_][\w:.-]*[\s/>]", lowered):
            return 45
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        parsed = parse_xml(payload, limits)
        findings: list[Finding] = []
        if not parsed.well_formed:
            findings.append(error("xml-malformed", f"XML is not well formed: {parsed.error}"))
        if parsed.doctype:
            findings.append(
                warning("xml-doctype", f"document declares a DOCTYPE: {parsed.doctype[:256]}")
            )
        if parsed.has_internal_subset:
            findings.append(
                warning(
                    "xml-internal-subset",
                    "document declares an internal DTD subset",
                )
            )
        if parsed.entity_names:
            findings.append(
                warning(
                    "xml-entities",
                    f"{len(parsed.entity_names)} entity declaration(s) found",
                )
            )
        if parsed.external_entities:
            findings.append(
                error(
                    "xml-external-entity",
                    f"{parsed.external_entities} external entity reference(s) found",
                )
            )
        if parsed.truncated:
            findings.append(warning("xml-truncated", "XML inspection hit the configured limit"))
        tag_counts = Counter(element.local_name for element in parsed.elements)
        metadata = {
            "root": local_name(parsed.root) if parsed.root else None,
            "version": parsed.version,
            "encoding": parsed.encoding,
            "doctype": parsed.doctype,
            "element_count": parsed.element_count,
            "max_depth": parsed.max_depth,
            "attribute_count": parsed.attribute_count,
            "text_bytes": parsed.text_bytes,
            "entity_names": list(parsed.entity_names[:50]),
            "external_entities": parsed.external_entities,
            "processing_instructions": parsed.processing_instructions,
            "comments": parsed.comments,
        }
        return report_for(
            self,
            payload,
            detected=parsed.well_formed,
            metadata=metadata,
            structure={
                "elements": dict(tag_counts.most_common(32)),
                "well_formed": parsed.well_formed,
            },
            findings=findings,
        )


class SvgAdapter(BaseFormatAdapter):
    format_id = "svg"
    name = "SVG image"
    extensions = (".svg",)
    mime_types = ("image/svg+xml",)
    capabilities = _ACTIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data:
            return 0
        stripped, _, _ = _strip_bom(data)
        lowered = stripped.lstrip()[:4096].lower()
        if b"<svg" not in lowered:
            return 0
        if lowered.startswith(b"<?xml") or lowered.startswith(b"<svg") or b"<svg" in lowered:
            return 100
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        parsed = parse_xml(payload, limits)
        findings: list[Finding] = []
        if not parsed.well_formed:
            findings.append(error("svg-malformed", f"SVG is not well formed: {parsed.error}"))
        root = local_name(parsed.root) if parsed.root else None
        if root is not None and root.lower() != "svg":
            findings.append(warning("svg-root", f"document root is {root!r}, not 'svg'"))
        if parsed.doctype:
            findings.append(warning("svg-doctype", "SVG declares a DOCTYPE"))
        if parsed.external_entities:
            findings.append(error("svg-external-entity", "SVG contains external entity references"))

        scripts = 0
        foreign_objects = 0
        event_handlers: list[str] = []
        references: list[dict[str, str]] = []
        active_styles: list[str] = []
        widths: list[str] = []
        heights: list[str] = []
        view_box: str | None = None
        for element in parsed.elements:
            name = element.local_name.lower()
            if element.depth == 1:
                width = attribute(element, "width")
                height = attribute(element, "height")
                view_box = attribute(element, "viewBox") or view_box
                if width:
                    widths.append(width)
                if height:
                    heights.append(height)
            if name == "script":
                scripts += 1
            elif name in {"foreignobject"}:
                foreign_objects += 1
            for key in element.attributes:
                key_local = key.rsplit(" ", 1)[-1].lower()
                if key_local.startswith("on"):
                    event_handlers.append(f"{name}.{key_local}")
            for key in ("href", "xlink:href"):
                value = attribute(element, key)
                if value:
                    kind = _classify_target(value)
                    if name in {"use", "image", "a", "script", "feimage"} or kind == "external":
                        references.append(
                            {
                                "element": name,
                                "target": value[:512],
                                "kind": kind,
                            }
                        )
            if (
                name == "style"
                and element.text
                and re.search(
                    r"(?i)(@import|url\s*\(\s*['\"]?(?:https?|file|javascript):)",
                    element.text,
                )
            ):
                active_styles.append(element.text[:256])
            if name == "script" and element.text:
                active_styles.append("script-body")

        references = references[:200]
        if scripts:
            findings.append(warning("svg-script", f"{scripts} script element(s) found"))
        if foreign_objects:
            findings.append(
                warning(
                    "svg-foreign-object",
                    f"{foreign_objects} foreignObject element(s) found",
                )
            )
        if event_handlers:
            findings.append(
                warning(
                    "svg-event-handlers",
                    f"{len(event_handlers)} inline event handler(s) found",
                )
            )
        if active_styles:
            findings.append(warning("svg-active-style", "SVG style or script content is active"))
        findings.extend(_scheme_findings(references, location="svg", code_prefix="svg"))
        metadata = {
            "root": root,
            "width": widths[0] if widths else None,
            "height": heights[0] if heights else None,
            "view_box": view_box,
            "element_count": parsed.element_count,
            "max_depth": parsed.max_depth,
            "scripts": scripts,
            "foreign_objects": foreign_objects,
            "event_handlers": event_handlers,
            "references": len(references),
            "external_references": sum(
                1 for reference in references if reference["kind"] == "external"
            ),
            "javascript_references": sum(
                1 for reference in references if reference["kind"] == "javascript"
            ),
            "data_references": sum(1 for reference in references if reference["kind"] == "data"),
        }
        return report_for(
            self,
            payload,
            detected=parsed.well_formed,
            metadata=metadata,
            structure={"references": references},
            findings=findings,
        )


_RTF_OBJECT_WORDS = {
    "object",
    "objdata",
    "objclass",
    "objname",
    "objemb",
    "objlink",
    "objautlink",
    "objupdate",
    "objalias",
    "objsect",
    "objitem",
}
_RTF_FIELD_WORDS = {"field", "fldinst", "fldrslt", "fldtype"}
_RTF_SECURITY_WORDS = {
    "htmltag",
    "datastore",
    "mhtml",
    "pict",
    "shppict",
    "nonshppict",
    "bin",
    "dde",
    "ddeauto",
    "include",
    "includesvg",
}


@dataclass(frozen=True, slots=True)
class _RtfResult:
    groups: int
    max_depth: int
    objects: int
    fields: int
    pict: int
    binary_bytes: int
    controls: Counter[str]
    destinations: tuple[str, ...]
    text_bytes: int
    unbalanced: bool
    depth_exceeded: bool
    truncated: bool


def _rtf_scan(data: bytes, limits: InspectionLimits) -> _RtfResult:
    position = 0
    depth = 0
    max_depth = 0
    groups = 0
    objects = 0
    fields = 0
    pict = 0
    binary_bytes = 0
    text_bytes = 0
    controls: Counter[str] = Counter()
    destinations: list[str] = []
    unbalanced = False
    depth_exceeded = False
    truncated = False
    last_star = False
    length = len(data)
    while position < length:
        byte = data[position]
        if byte == 0x7B:
            depth += 1
            groups += 1
            max_depth = max(max_depth, depth)
            if depth > limits.max_depth:
                depth_exceeded = True
                break
            position += 1
            last_star = False
            continue
        if byte == 0x7D:
            depth -= 1
            if depth < 0:
                unbalanced = True
                break
            position += 1
            last_star = False
            continue
        if byte == 0x5C:
            position += 1
            if position >= length:
                truncated = True
                break
            symbol = data[position]
            if symbol in b"\\{}":
                position += 1
                last_star = False
                continue
            if symbol == 0x27:
                position = min(position + 3, length)
                last_star = False
                continue
            if symbol in b"\r\n":
                position += 1
                last_star = False
                continue
            if symbol == 0x2A:
                last_star = True
                position += 1
                continue
            if 0x41 <= symbol <= 0x5A or 0x61 <= symbol <= 0x7A:
                start = position
                position += 1
                while position < length and (
                    0x41 <= data[position] <= 0x5A or 0x61 <= data[position] <= 0x7A
                ):
                    position += 1
                word = data[start:position].decode("ascii").lower()
                controls[word] += 1
                if last_star:
                    destinations.append(word)
                    last_star = False
                sign = 1
                if position < length and data[position] in b"-+":
                    if data[position] == 0x2D:
                        sign = -1
                    position += 1
                number_start = position
                while position < length and 0x30 <= data[position] <= 0x39:
                    position += 1
                number = None
                if position > number_start:
                    number = sign * int(data[number_start:position])
                if position < length and data[position] == 0x20:
                    position += 1
                if word in _RTF_OBJECT_WORDS:
                    if word == "object":
                        objects += 1
                elif word in _RTF_FIELD_WORDS:
                    if word == "field":
                        fields += 1
                elif word in _RTF_SECURITY_WORDS and word in {
                    "pict",
                    "shppict",
                    "nonshppict",
                }:
                    pict += 1
                if word == "bin" and number and number > 0:
                    binary_bytes += number
                    position = min(position + number, length)
                continue
            position += 1
            last_star = False
            continue
        if 0x20 <= byte < 0x7F or byte >= 0x80:
            text_bytes += 1
        position += 1
    if depth != 0:
        unbalanced = True
    return _RtfResult(
        groups=groups,
        max_depth=max_depth,
        objects=objects,
        fields=fields,
        pict=pict,
        binary_bytes=binary_bytes,
        controls=controls,
        destinations=tuple(destinations[:100]),
        text_bytes=text_bytes,
        unbalanced=unbalanced,
        depth_exceeded=depth_exceeded,
        truncated=truncated,
    )


class RtfAdapter(BaseFormatAdapter):
    format_id = "rtf"
    name = "Rich Text Format document"
    extensions = (".rtf",)
    mime_types = ("application/rtf", "text/rtf")
    capabilities = _ACTIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        stripped, _, _ = _strip_bom(data)
        return 100 if stripped.lstrip()[:16].startswith(b"{\\rtf") else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        result = _rtf_scan(payload, limits)
        findings: list[Finding] = []
        if result.unbalanced:
            findings.append(error("rtf-unbalanced", "RTF braces are unbalanced"))
        if result.depth_exceeded:
            findings.append(
                warning("rtf-depth-limit", "RTF group depth exceeded the inspection limit")
            )
        if result.truncated:
            findings.append(warning("rtf-truncated", "RTF payload ends mid-control"))
        if result.objects:
            findings.append(
                warning(
                    "rtf-embedded-object",
                    f"{result.objects} embedded object group(s) found",
                )
            )
        if result.fields:
            findings.append(info("rtf-fields", f"{result.fields} field group(s) found"))
        if result.pict:
            findings.append(info("rtf-picture", f"{result.pict} picture group(s) found"))
        if result.binary_bytes:
            findings.append(
                info(
                    "rtf-binary-data",
                    f"{result.binary_bytes} bytes declared by binary control words",
                )
            )
        lowered = payload[: limits.max_text_bytes].lower()
        external_markers = [
            marker for marker in (b"http://", b"https://", b"file://", b"\\\\") if marker in lowered
        ]
        if external_markers:
            findings.append(warning("rtf-external-reference", "RTF contains external references"))
        field_markers = [
            marker
            for marker in (b"hyperlink", b"includepicture", b"includetext", b"dde")
            if marker in lowered
        ]
        if field_markers:
            findings.append(
                warning(
                    "rtf-active-field",
                    "RTF contains a field capable of external interaction",
                )
            )
        if b"objlink" in lowered or b"objautlink" in lowered:
            findings.append(warning("rtf-linked-object", "RTF contains a linked embedded object"))
        if b"htmltag" in lowered:
            findings.append(warning("rtf-html", "RTF contains embedded HTML content"))
        metadata = {
            "groups": result.groups,
            "max_depth": result.max_depth,
            "objects": result.objects,
            "fields": result.fields,
            "pictures": result.pict,
            "binary_bytes": result.binary_bytes,
            "text_bytes": result.text_bytes,
            "destinations": list(result.destinations),
            "external_reference": bool(external_markers),
            "active_field": bool(field_markers),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"control_words": dict(result.controls.most_common(64))},
            findings=findings,
        )


ADAPTERS = (
    TextAdapter(),
    MarkdownAdapter(),
    HtmlAdapter(),
    XmlAdapter(),
    SvgAdapter(),
    RtfAdapter(),
)
