from __future__ import annotations

import posixpath
import re
from typing import Any

from dochazard.formats.base import (
    BaseFormatAdapter,
    check_payload,
    error,
    info,
    report_for,
    warning,
)
from dochazard.formats.detection import classify_target
from dochazard.formats.models import (
    Finding,
    FormatCapability,
    InspectionLimits,
    InspectionReport,
)
from dochazard.formats.xmlutil import SafeXml, XmlElement, attribute, parse_xml
from dochazard.formats.ziputil import ZipInspection, inspect_zip, read_member

__all__ = [
    "ADAPTERS",
    "DocxAdapter",
    "EpubAdapter",
    "OdpAdapter",
    "OdsAdapter",
    "OdtAdapter",
    "PptxAdapter",
    "XlsxAdapter",
]

_OFFICE_CAPABILITIES = frozenset(
    {
        FormatCapability.DETECT,
        FormatCapability.INSPECT,
        FormatCapability.METADATA,
        FormatCapability.EMBEDDED_CONTENT,
        FormatCapability.ARCHIVE,
        FormatCapability.ACTIVE_CONTENT,
        FormatCapability.CHECKSUM,
    }
)
_ZIP_LIMITS = InspectionLimits()

_RISKY_FORMULA_RE = re.compile(
    r"(?i)\b(?:WEBSERVICE|HYPERLINK|RTD|DDE|EXEC|CALL|REGISTER\.ID|IMPORTXML|"
    r"IMPORTRANGE|FILTERXML|WEBSERVICE)\s*\("
)
_EXTERNAL_REFERENCE_RE = re.compile(r"\[[^\]]+\]")
_ACTIVE_FIELD_RE = re.compile(r"(?i)\b(?:DDE|DDEAUTO|INCLUDETEXT|INCLUDEPICTURE)\b")


def _names(zip_inspection: ZipInspection) -> tuple[str, ...]:
    return tuple(entry.name for entry in zip_inspection.entries)


def _package_xml(
    data: bytes,
    name: str,
    limits: InspectionLimits,
    findings: list[Finding],
    *,
    required: bool = False,
) -> SafeXml | None:
    raw = read_member(data, name, limits)
    if raw is None:
        if required:
            findings.append(
                error("office-missing-part", f"required package part is missing: {name}")
            )
        return None
    parsed = parse_xml(raw, limits)
    if not parsed.well_formed:
        findings.append(
            error(
                "office-malformed-part",
                f"package part is not well-formed XML: {name}",
            )
        )
    return parsed


def _relationship_kind(type_uri: str) -> str:
    return type_uri.rstrip("/").rsplit("/", 1)[-1]


def _relationships(
    data: bytes,
    names: tuple[str, ...],
    limits: InspectionLimits,
    findings: list[Finding],
    *,
    prefix: str,
) -> list[dict[str, Any]]:
    relationships: list[dict[str, Any]] = []
    rels_names = sorted(name for name in names if name.endswith(".rels"))
    for rels_name in rels_names[: limits.max_entries]:
        parsed = _package_xml(data, rels_name, limits, findings)
        if parsed is None:
            continue
        for element in parsed.find("Relationship"):
            target = attribute(element, "Target") or ""
            mode = attribute(element, "TargetMode") or ""
            type_uri = attribute(element, "Type") or ""
            kind = classify_target(target)
            external = mode.lower() == "external" or kind in {
                "external",
                "file",
                "javascript",
                "data",
            }
            relationship = {
                "source": rels_name,
                "id": attribute(element, "Id"),
                "type": _relationship_kind(type_uri),
                "type_uri": type_uri,
                "target": target[:512],
                "target_mode": mode,
                "kind": kind,
                "external": external,
            }
            relationships.append(relationship)
            if external:
                findings.append(
                    warning(
                        f"{prefix}-external-relationship",
                        f"{relationship['type'] or 'relationship'} targets {target[:256]}",
                        location=rels_name,
                    )
                )
            if kind in {"javascript", "data"}:
                findings.append(
                    error(
                        f"{prefix}-active-target",
                        f"relationship uses an active URL scheme: {target[:256]}",
                        location=rels_name,
                    )
                )
    return relationships[:500]


def _content_types(
    data: bytes,
    limits: InspectionLimits,
    findings: list[Finding],
) -> tuple[dict[str, str], dict[str, str]]:
    parsed = _package_xml(data, "[Content_Types].xml", limits, findings)
    if parsed is None:
        return {}, {}
    overrides: dict[str, str] = {}
    defaults: dict[str, str] = {}
    for element in parsed.elements:
        name = element.local_name.lower()
        if name == "override":
            part = attribute(element, "PartName")
            content_type = attribute(element, "ContentType")
            if part and content_type:
                overrides[part] = content_type
        elif name == "default":
            extension = attribute(element, "Extension")
            content_type = attribute(element, "ContentType")
            if extension and content_type:
                defaults[extension.lower()] = content_type
    return overrides, defaults


def _find(parsed: SafeXml, name: str) -> tuple[XmlElement, ...]:
    return parsed.find(name)


def _text_of(element: XmlElement) -> str:
    return element.text.strip()


def _has_macro(names: tuple[str, ...], overrides: dict[str, str]) -> bool:
    lowered = {name.lower() for name in names}
    return any(name.endswith("vbaproject.bin") for name in lowered) or any(
        "macroenabled" in content_type.lower() or "vbaproject" in part.lower()
        for part, content_type in overrides.items()
    )


def _embedded_parts(names: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        name
        for name in names
        if "/embeddings/" in f"/{name.lower()}" or "/activex/" in f"/{name.lower()}"
    )


def _count_media(names: tuple[str, ...]) -> int:
    return sum(
        1 for name in names if name.lower().startswith(("word/media/", "ppt/media/", "xl/media/"))
    )


class DocxAdapter(BaseFormatAdapter):
    format_id = "docx"
    name = "Word OOXML document"
    extensions = (".docx",)
    mime_types = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",)
    capabilities = _OFFICE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data.startswith(b"PK"):
            return 0
        names = set(_zip_names_quick(data))
        if "word/document.xml" in names and "[Content_Types].xml" in names:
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
        package = inspect_zip(payload, limits)
        findings = list(package.findings)
        names = _names(package)
        overrides, _ = _content_types(payload, limits, findings)
        if "word/document.xml" not in names:
            findings.append(
                error("docx-document-part", "Word package has no word/document.xml part")
            )
        relationships = _relationships(payload, names, limits, findings, prefix="docx")
        document = _package_xml(payload, "word/document.xml", limits, findings, required=True)
        paragraphs = tables = 0
        fields: list[str] = []
        alt_chunks = objects = sub_documents = external_data = 0
        if document is not None:
            paragraphs = len(_find(document, "p"))
            tables = len(_find(document, "tbl"))
            alt_chunks = len(_find(document, "altChunk"))
            objects = len(_find(document, "object")) + len(_find(document, "oleObject"))
            sub_documents = len(_find(document, "subDoc"))
            external_data = len(_find(document, "externalData"))
            for element in document.elements:
                name = element.local_name.lower()
                if name == "instrtext" and element.text.strip():
                    fields.append(element.text.strip()[:256])
                elif name == "fldsimple":
                    value = attribute(element, "instr")
                    if value:
                        fields.append(value[:256])
        settings = _package_xml(payload, "word/settings.xml", limits, findings)
        attached_templates: list[str] = []
        if settings is not None:
            for element in settings.find("attachedTemplate"):
                target = attribute(element, "id") or ""
                attached_templates.append(target)
        macros = _has_macro(names, overrides)
        embedded = _embedded_parts(names)
        if macros:
            findings.append(warning("docx-macros", "Word package contains VBA macros"))
        if embedded:
            findings.append(
                warning(
                    "docx-embedded-object",
                    f"{len(embedded)} embedded object part(s) found",
                )
            )
        if alt_chunks:
            findings.append(warning("docx-altchunk", f"{alt_chunks} altChunk element(s) found"))
        if objects:
            findings.append(warning("docx-object", f"{objects} embedded object element(s) found"))
        if sub_documents:
            findings.append(
                warning("docx-subdocument", f"{sub_documents} sub-document reference(s) found")
            )
        if external_data:
            findings.append(
                warning("docx-external-data", f"{external_data} external data reference(s) found")
            )
        active_fields = [field for field in fields if _ACTIVE_FIELD_RE.search(field)]
        if active_fields:
            findings.append(
                warning(
                    "docx-active-field",
                    f"{len(active_fields)} field(s) can include external content",
                )
            )
        hyperlink_fields = [field for field in fields if "HYPERLINK" in field.upper()]
        if hyperlink_fields:
            findings.append(
                info("docx-hyperlink-field", f"{len(hyperlink_fields)} hyperlink field(s) found")
            )
        if attached_templates:
            findings.append(
                warning("docx-attached-template", "document references an attached template")
            )
        external_relationships = [rel for rel in relationships if rel["external"]]
        metadata = {
            "paragraphs": paragraphs,
            "tables": tables,
            "field_instructions": len(fields),
            "active_fields": len(active_fields),
            "alt_chunks": alt_chunks,
            "objects": objects,
            "sub_documents": sub_documents,
            "external_data": external_data,
            "relationships": len(relationships),
            "external_relationships": len(external_relationships),
            "attached_templates": attached_templates,
            "macros": macros,
            "embedded_parts": len(embedded),
            "media_parts": _count_media(names),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"relationships": relationships, "parts": list(names[:500])},
            findings=findings,
            entries=package.entries,
        )


class PptxAdapter(BaseFormatAdapter):
    format_id = "pptx"
    name = "PowerPoint OOXML presentation"
    extensions = (".pptx",)
    mime_types = ("application/vnd.openxmlformats-officedocument.presentationml.presentation",)
    capabilities = _OFFICE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data.startswith(b"PK"):
            return 0
        names = set(_zip_names_quick(data))
        if "ppt/presentation.xml" in names and "[Content_Types].xml" in names:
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
        package = inspect_zip(payload, limits)
        findings = list(package.findings)
        names = _names(package)
        overrides, _ = _content_types(payload, limits, findings)
        if "ppt/presentation.xml" not in names:
            findings.append(
                error(
                    "pptx-presentation-part",
                    "PowerPoint package has no ppt/presentation.xml part",
                )
            )
        relationships = _relationships(payload, names, limits, findings, prefix="pptx")
        slides = sorted(name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name))
        slide_elements = 0
        media_references = 0
        ole_objects = 0
        hyperlinks = 0
        for name in slides[: limits.max_entries]:
            parsed = _package_xml(payload, name, limits, findings)
            if parsed is None:
                continue
            slide_elements += len(parsed.elements)
            ole_objects += len(_find(parsed, "oleObj"))
            media_references += len(_find(parsed, "media"))
            media_references += len(_find(parsed, "videoFile"))
            media_references += len(_find(parsed, "audioFile"))
            hyperlinks += len(_find(parsed, "hlinkClick"))
        macros = _has_macro(names, overrides)
        embedded = _embedded_parts(names)
        if macros:
            findings.append(warning("pptx-macros", "presentation contains VBA macros"))
        if embedded:
            findings.append(
                warning(
                    "pptx-embedded-object",
                    f"{len(embedded)} embedded object part(s) found",
                )
            )
        if ole_objects:
            findings.append(warning("pptx-ole-object", f"{ole_objects} OLE object(s) found"))
        if media_references:
            findings.append(info("pptx-media", f"{media_references} media reference(s) found"))
        external_relationships = [rel for rel in relationships if rel["external"]]
        if external_relationships:
            findings.append(
                warning(
                    "pptx-external-content",
                    f"{len(external_relationships)} external relationship(s) found",
                )
            )
        metadata = {
            "slides": len(slides),
            "slide_elements": slide_elements,
            "media_references": media_references,
            "ole_objects": ole_objects,
            "hyperlinks": hyperlinks,
            "relationships": len(relationships),
            "external_relationships": len(external_relationships),
            "macros": macros,
            "embedded_parts": len(embedded),
            "media_parts": _count_media(names),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"relationships": relationships, "slides": slides[:500]},
            findings=findings,
            entries=package.entries,
        )


class XlsxAdapter(BaseFormatAdapter):
    format_id = "xlsx"
    name = "Excel OOXML workbook"
    extensions = (".xlsx",)
    mime_types = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",)
    capabilities = _OFFICE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data.startswith(b"PK"):
            return 0
        names = set(_zip_names_quick(data))
        if "xl/workbook.xml" in names and "[Content_Types].xml" in names:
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
        package = inspect_zip(payload, limits)
        findings = list(package.findings)
        names = _names(package)
        overrides, _ = _content_types(payload, limits, findings)
        if "xl/workbook.xml" not in names:
            findings.append(
                error("xlsx-workbook-part", "Excel package has no xl/workbook.xml part")
            )
        relationships = _relationships(payload, names, limits, findings, prefix="xlsx")
        workbook = _package_xml(payload, "xl/workbook.xml", limits, findings, required=True)
        sheets = _find(workbook, "sheet") if workbook is not None else ()
        defined_names = (
            [_text_of(element) for element in _find(workbook, "definedName") if _text_of(element)]
            if workbook is not None
            else []
        )
        worksheet_names = sorted(
            name for name in names if re.fullmatch(r"xl/worksheets/[^/]+\.xml", name)
        )
        formulas: list[dict[str, Any]] = []
        cells = 0
        for name in worksheet_names[: limits.max_entries]:
            parsed = _package_xml(payload, name, limits, findings)
            if parsed is None:
                continue
            cells += len(_find(parsed, "c"))
            for element in _find(parsed, "f"):
                expression = element.text.strip()
                if not expression:
                    continue
                functions = sorted(
                    {
                        match.group(1).upper()
                        for match in re.finditer(r"(?i)\b([A-Z][A-Z0-9_.]*)\s*\(", expression)
                    }
                )
                formulas.append(
                    {
                        "part": name,
                        "expression": expression[:512],
                        "functions": functions,
                        "external_reference": bool(_EXTERNAL_REFERENCE_RE.search(expression)),
                        "risky": bool(_RISKY_FORMULA_RE.search(expression)),
                    }
                )
                if len(formulas) >= 500:
                    break
        external_links = [
            name
            for name in names
            if name.lower().startswith("xl/externallinks/") and name.lower().endswith(".xml")
        ]
        connections = [name for name in names if name.lower() == "xl/connections.xml"]
        query_tables = [name for name in names if name.lower().startswith("xl/querytables/")]
        macros = _has_macro(names, overrides)
        embedded = _embedded_parts(names)
        if macros:
            findings.append(warning("xlsx-macros", "workbook contains VBA macros"))
        if embedded:
            findings.append(
                warning(
                    "xlsx-embedded-object",
                    f"{len(embedded)} embedded object part(s) found",
                )
            )
        if external_links:
            findings.append(
                warning(
                    "xlsx-external-links",
                    f"{len(external_links)} external link part(s) found",
                )
            )
        if connections or query_tables:
            findings.append(
                warning(
                    "xlsx-connections",
                    "workbook contains external data connections",
                )
            )
        risky = [formula for formula in formulas if formula["risky"]]
        external_formulas = [formula for formula in formulas if formula["external_reference"]]
        if risky:
            findings.append(
                warning(
                    "xlsx-risky-formula",
                    f"{len(risky)} formula(s) use external-capable functions",
                )
            )
        if external_formulas:
            findings.append(
                warning(
                    "xlsx-external-formula",
                    f"{len(external_formulas)} formula(s) reference external workbooks",
                )
            )
        metadata = {
            "sheets": len(sheets),
            "worksheet_parts": len(worksheet_names),
            "cells": cells,
            "formulas": len(formulas),
            "risky_formulas": len(risky),
            "external_formulas": len(external_formulas),
            "defined_names": len(defined_names),
            "relationships": len(relationships),
            "external_relationships": sum(
                1 for relationship in relationships if relationship["external"]
            ),
            "external_links": len(external_links),
            "connections": len(connections) + len(query_tables),
            "macros": macros,
            "embedded_parts": len(embedded),
            "media_parts": _count_media(names),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={
                "relationships": relationships,
                "formulas": formulas[:200],
                "defined_names": defined_names[:200],
            },
            findings=findings,
            entries=package.entries,
        )


_ODF_MEDIA_TYPES = {
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "odp": "application/vnd.oasis.opendocument.presentation",
}


class _OdfAdapter(BaseFormatAdapter):
    odf_kind = "odt"

    def sniff(self, data: bytes) -> int:
        if not data.startswith(b"PK"):
            return 0
        names = set(_zip_names_quick(data))
        if "content.xml" not in names:
            return 0
        mimetype = _zip_member_prefix(data, "mimetype", 128)
        expected = _ODF_MEDIA_TYPES[self.odf_kind].encode()
        if mimetype is not None and mimetype.strip() == expected:
            return 100
        if "META-INF/manifest.xml" in names:
            return 55
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        package = inspect_zip(payload, limits)
        findings = list(package.findings)
        names = _names(package)
        expected = _ODF_MEDIA_TYPES[self.odf_kind]
        mimetype = read_member(payload, "mimetype", limits, max_bytes=256)
        declared = mimetype.decode("ascii", "replace").strip() if mimetype else None
        if declared is None:
            findings.append(error("odf-mimetype-missing", "ODF package has no mimetype part"))
        elif declared != expected:
            findings.append(
                warning(
                    "odf-mimetype-mismatch",
                    f"mimetype is {declared!r}; expected {expected!r}",
                )
            )
        if "content.xml" not in names:
            findings.append(error("odf-content-part", "ODF package has no content.xml part"))
        content = _package_xml(payload, "content.xml", limits, findings, required=True)
        meta = _package_xml(payload, "meta.xml", limits, findings)
        manifest = _package_xml(payload, "META-INF/manifest.xml", limits, findings)
        paragraphs = tables = frames = 0
        texts: list[str] = []
        if content is not None:
            paragraphs = len(_find(content, "p"))
            tables = len(_find(content, "table"))
            frames = len(_find(content, "page"))
            for element in content.elements:
                if element.local_name.lower() == "p" and element.text:
                    texts.append(element.text[:256])
        metadata_values: dict[str, Any] = {}
        if meta is not None:
            for element in meta.elements:
                name = element.local_name.lower()
                if name in {"title", "creator", "generator", "language", "date"} and element.text:
                    metadata_values.setdefault(name, element.text[:256])
        references: list[dict[str, str]] = []
        scripts = 0
        embedded = 0
        active_styles = 0
        if content is not None:
            for element in content.elements:
                name = element.local_name.lower()
                if name == "script":
                    scripts += 1
                if name in {"object", "object-ole"}:
                    embedded += 1
                for key in element.attributes:
                    key_local = key.rsplit(" ", 1)[-1].lower()
                    if key_local == "href":
                        target = element.attributes[key]
                        if target:
                            references.append(
                                {
                                    "element": name,
                                    "target": target[:512],
                                    "kind": classify_target(target),
                                }
                            )
                    if key_local.startswith("on"):
                        active_styles += 1
                if (
                    name == "style"
                    and element.text
                    and re.search(
                        r"(?i)(@import|url\s*\(\s*['\"]?(?:https?|file|javascript):)",
                        element.text,
                    )
                ):
                    active_styles += 1
        manifest_entries: list[dict[str, Any]] = []
        encrypted = False
        if manifest is not None:
            for element in manifest.elements:
                name = element.local_name.lower()
                if name == "file-entry":
                    entry = {
                        "path": attribute(element, "full-path"),
                        "media_type": attribute(element, "media-type"),
                    }
                    manifest_entries.append(entry)
                elif name == "encryption-data":
                    encrypted = True
        if scripts:
            findings.append(warning("odf-scripts", f"{scripts} script element(s) found"))
        if embedded:
            findings.append(warning("odf-embedded-object", f"{embedded} embedded object(s) found"))
        if active_styles:
            findings.append(warning("odf-active-content", "active attributes or styles found"))
        dangerous = [
            reference
            for reference in references
            if reference["kind"] in {"external", "file", "javascript", "data"}
        ]
        if dangerous:
            findings.append(
                warning(
                    "odf-external-reference",
                    f"{len(dangerous)} external or active reference(s) found",
                )
            )
        macro_parts = [
            name
            for name in names
            if name.lower().startswith(("basic/", "scripts/"))
            or name.lower().endswith(".py")
            or name.lower().endswith(".js")
        ]
        if macro_parts:
            findings.append(
                warning("odf-macros", f"{len(macro_parts)} macro or script part(s) found")
            )
        if encrypted:
            findings.append(warning("odf-encrypted", "ODF package declares encryption"))
        metadata = {
            "mimetype": declared,
            "paragraphs": paragraphs,
            "tables": tables,
            "pages": frames,
            "texts": texts[:20],
            "manifest_entries": len(manifest_entries),
            "encrypted": encrypted,
            "scripts": scripts,
            "embedded_objects": embedded,
            "active_content": active_styles,
            "references": len(references),
            "macro_parts": len(macro_parts),
            "document_metadata": metadata_values,
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={
                "relationships": references[:200],
                "manifest": manifest_entries[:200],
            },
            findings=findings,
            entries=package.entries,
        )


class OdtAdapter(_OdfAdapter):
    format_id = "odt"
    name = "OpenDocument text"
    extensions = (".odt",)
    mime_types = (_ODF_MEDIA_TYPES["odt"],)
    capabilities = _OFFICE_CAPABILITIES
    odf_kind = "odt"


class OdsAdapter(_OdfAdapter):
    format_id = "ods"
    name = "OpenDocument spreadsheet"
    extensions = (".ods",)
    mime_types = (_ODF_MEDIA_TYPES["ods"],)
    capabilities = _OFFICE_CAPABILITIES
    odf_kind = "ods"


class OdpAdapter(_OdfAdapter):
    format_id = "odp"
    name = "OpenDocument presentation"
    extensions = (".odp",)
    mime_types = (_ODF_MEDIA_TYPES["odp"],)
    capabilities = _OFFICE_CAPABILITIES
    odf_kind = "odp"


class EpubAdapter(BaseFormatAdapter):
    format_id = "epub"
    name = "EPUB publication"
    extensions = (".epub",)
    mime_types = ("application/epub+zip",)
    capabilities = _OFFICE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if not data.startswith(b"PK"):
            return 0
        names = set(_zip_names_quick(data))
        mimetype = _zip_member_prefix(data, "mimetype", 128)
        if mimetype is not None and mimetype.strip() == b"application/epub+zip":
            return 100
        if "META-INF/container.xml" in names:
            return 85
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        package = inspect_zip(payload, limits)
        findings = list(package.findings)
        names = _names(package)
        mimetype = read_member(payload, "mimetype", limits, max_bytes=256)
        declared = mimetype.decode("ascii", "replace").strip() if mimetype else None
        if declared != "application/epub+zip":
            findings.append(
                error(
                    "epub-mimetype",
                    "EPUB package does not declare application/epub+zip",
                )
            )
        container = _package_xml(payload, "META-INF/container.xml", limits, findings, required=True)
        root_path: str | None = None
        if container is not None:
            rootfiles = _find(container, "rootfile")
            if rootfiles:
                root_path = attribute(rootfiles[0], "full-path")
        if not root_path:
            findings.append(error("epub-rootfile", "EPUB container has no rootfile"))
        opf = _package_xml(payload, root_path, limits, findings) if root_path is not None else None
        opf_dir = posixpath.dirname(root_path) if root_path else ""
        title = language = identifier = package_version = None
        manifest_items: list[dict[str, Any]] = []
        spine_count = 0
        if opf is not None:
            package_version = (
                attribute(opf.find("package")[0], "version") if opf.find("package") else None
            )
            for element in opf.elements:
                name = element.local_name.lower()
                if name in {"title", "language", "identifier"} and element.text:
                    value = element.text.strip()[:256]
                    if name == "title" and not title:
                        title = value
                    elif name == "language" and not language:
                        language = value
                    elif name == "identifier" and not identifier:
                        identifier = value
                elif name == "item":
                    href = attribute(element, "href") or ""
                    resolved = posixpath.normpath(posixpath.join(opf_dir, href))
                    manifest_items.append(
                        {
                            "id": attribute(element, "id"),
                            "href": href[:512],
                            "path": resolved[:512],
                            "media_type": attribute(element, "media-type"),
                            "properties": (attribute(element, "properties") or "").split(),
                            "external": classify_target(href) == "external",
                        }
                    )
                elif name == "itemref":
                    spine_count += 1
        scripts: list[str] = []
        event_handlers: list[str] = []
        external_content: list[str] = []
        content_documents = [
            item
            for item in manifest_items
            if item["media_type"] in {"application/xhtml+xml", "text/html"}
        ]
        for item in content_documents[: limits.max_entries]:
            if item["external"]:
                continue
            parsed = _package_xml(payload, str(item["path"]), limits, findings)
            if parsed is None:
                continue
            for element in parsed.elements:
                name = element.local_name.lower()
                if name == "script":
                    scripts.append(str(item["path"]))
                for key in element.attributes:
                    key_local = key.rsplit(" ", 1)[-1].lower()
                    if key_local.startswith("on"):
                        event_handlers.append(f"{name}.{key_local}")
                    if key_local in {"href", "src"}:
                        target = element.attributes[key]
                        if classify_target(target) in {"external", "javascript", "data"}:
                            external_content.append(target[:512])
        remote_items = [item for item in manifest_items if item["external"]]
        scripted = [
            item
            for item in manifest_items
            if "scripted" in item["properties"]
            or (item["href"] or "").lower().endswith((".js", ".mjs"))
        ]
        encrypted = "META-INF/encryption.xml" in names
        if scripts:
            findings.append(
                warning("epub-script", f"{len(scripts)} content document(s) contain scripts")
            )
        if scripted:
            findings.append(
                warning("epub-scripted", f"{len(scripted)} manifest item(s) declare scripts")
            )
        if event_handlers:
            findings.append(
                warning(
                    "epub-event-handlers",
                    f"{len(event_handlers)} inline event handler(s) found",
                )
            )
        if remote_items:
            findings.append(
                warning(
                    "epub-remote-resources",
                    f"{len(remote_items)} remote manifest item(s) found",
                )
            )
        if external_content:
            findings.append(
                warning(
                    "epub-external-content",
                    f"{len(external_content)} external or active resource reference(s) found",
                )
            )
        if encrypted:
            findings.append(info("epub-encryption", "EPUB package includes encryption metadata"))
        fonts = [item for item in manifest_items if "font" in (item["media_type"] or "")]
        metadata = {
            "mimetype": declared,
            "rootfile": root_path,
            "package_version": package_version,
            "title": title,
            "language": language,
            "identifier": identifier,
            "manifest_items": len(manifest_items),
            "spine_items": spine_count,
            "content_documents": len(content_documents),
            "scripted_documents": len(scripts),
            "scripted_items": len(scripted),
            "event_handlers": len(event_handlers),
            "remote_resources": len(remote_items),
            "external_content": len(external_content),
            "encrypted": encrypted,
            "fonts": len(fonts),
        }
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={
                "manifest": manifest_items[:500],
                "scripts": scripts[:200],
                "remote_resources": [item["path"] for item in remote_items][:200],
            },
            findings=findings,
            entries=package.entries,
        )


def _zip_names_quick(data: bytes) -> tuple[str, ...]:
    from dochazard.formats.ziputil import zip_names

    return zip_names(data)


def _zip_member_prefix(data: bytes, name: str, limit: int) -> bytes | None:
    member = read_member(data, name, _ZIP_LIMITS, max_bytes=limit)
    return member


ADAPTERS = (
    DocxAdapter(),
    PptxAdapter(),
    XlsxAdapter(),
    OdtAdapter(),
    OdsAdapter(),
    OdpAdapter(),
    EpubAdapter(),
)
