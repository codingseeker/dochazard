from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfString
from dochazard.generators.builder import create_module_document
from dochazard.modules.checks import (
    check_metadata,
    check_metadata_xml_invalid,
    check_metadata_xml_valid,
    check_module_marker,
)
from dochazard.modules.manifest import (
    FeatureValidator,
    Module,
    ModuleCategory,
    ModuleCheck,
    ModuleContext,
    ModuleManifest,
    SafetyClassification,
)

__all__ = ["MODULES"]

_CATEGORY = ModuleCategory.METADATA


def _combine(
    module_id: str,
    *checks: Callable[[LoadedPdf], tuple[ModuleCheck, ...]],
) -> FeatureValidator:
    def validate(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
        results = list(check_module_marker(loaded, module_id))
        for check_function in checks:
            results.extend(check_function(loaded))
        return tuple(results)

    return validate


def _manifest(
    module_id: str,
    name: str,
    description: str,
    target_feature: str,
    expected_document_behavior: str,
    expected_security_behavior: str,
    *,
    safety: SafetyClassification = SafetyClassification.PASSIVE,
    references: tuple[str, ...] = (),
    tags: tuple[str, ...] = (),
    notes: tuple[str, ...] = (),
) -> ModuleManifest:
    return ModuleManifest(
        id=module_id,
        name=name,
        description=description,
        category=_CATEGORY,
        target_feature=target_feature,
        expected_document_behavior=expected_document_behavior,
        expected_security_behavior=expected_security_behavior,
        safety_classification=safety,
        references=references,
        tags=tags,
        notes=notes,
    )


def _xmp(title: str, extra: bytes = b"") -> bytes:
    return (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b'<dc:title><rdf:Alt><rdf:li xml:lang="x-default">'
        + title.encode("utf-8")
        + b"</rdf:li></rdf:Alt></dc:title>"
        + extra
        + b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )


def _generate_basic(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-001"
    assembly = create_module_document(
        module_id,
        "XMP metadata stream",
        "The catalog exposes a basic well-formed XMP metadata stream.",
        seed=context.seed,
    )
    assembly.add_xmp_metadata(_xmp("DocHazard PDF-METADATA-001"))
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_namespaces(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-002"
    assembly = create_module_document(
        module_id,
        "XMP namespaces and packets",
        "The XMP packet declares Dublin Core, PDF and XMP namespaces.",
        seed=context.seed,
    )
    extra = (
        b'<rdf:Description rdf:about="" xmlns:pdf="http://ns.adobe.com/pdf/1.3/" '
        b'xmlns:xmp="http://ns.adobe.com/xap/1.0/">'
        b"<pdf:Producer>DocHazard</pdf:Producer>"
        b"<xmp:CreatorTool>DocHazard PDF-METADATA-002</xmp:CreatorTool>"
        b"</rdf:Description>"
    )
    assembly.add_xmp_metadata(_xmp("DocHazard PDF-METADATA-002", extra))
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_entity(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-003"
    assembly = create_module_document(
        module_id,
        "XMP XML entity fixture",
        "The XMP packet contains an inert internal entity declaration.",
        seed=context.seed,
    )
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<!DOCTYPE x:xmpmeta [<!ENTITY dh "DocHazard PDF-METADATA-003">]>'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b"<dc:title>&dh;</dc:title>"
        b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    assembly.add_xmp_metadata(xml)
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_malformed(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-004"
    assembly = create_module_document(
        module_id,
        "Malformed XML metadata",
        "The XMP metadata stream contains intentionally unclosed XML.",
        seed=context.seed,
    )
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b"<rdf:RDF>"
        b"<rdf:Description><dc:title>PDF-METADATA-004"
    )
    assembly.add_xmp_metadata(xml)
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_encoding(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-005"
    assembly = create_module_document(
        module_id,
        "XMP metadata encoding variation",
        "The XMP packet uses a UTF-8 declaration and numeric character references.",
        seed=context.seed,
    )
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        b"<dc:title>DocHazard PDF-METADATA-005 &#x2014; encoding fixture</dc:title>"
        b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    assembly.add_xmp_metadata(xml)
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_namespace_mismatch(context: ModuleContext) -> bytes:
    module_id = "PDF-METADATA-006"
    assembly = create_module_document(
        module_id,
        "XML namespace inconsistency",
        "A Dublin Core prefix is bound to a deliberately incorrect namespace URI.",
        seed=context.seed,
    )
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        b'<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        b'<rdf:Description rdf:about="" xmlns:dc="https://example.invalid/not-dublin-core/">'
        b"<dc:title>DocHazard PDF-METADATA-006</dc:title>"
        b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    assembly.add_xmp_metadata(xml)
    assembly.set_info_entry("DocHazardMetadata", PdfString.from_text(module_id))
    return assembly.finish()


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-METADATA-001",
            "XMP metadata stream",
            "The catalog exposes a basic well-formed XMP metadata stream.",
            "catalog /Metadata XMP stream",
            "The document contains a /Metadata stream with well-formed XMP.",
            "A document processor may parse the XMP packet for metadata.",
            references=("ISO 16684-1:2019", "ISO 32000-2:2020 14.3.2"),
            tags=("xmp",),
        ),
        generate=_generate_basic,
        validate_features=_combine(
            "PDF-METADATA-001",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-001"),
            check_metadata_xml_valid,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-METADATA-002",
            "XMP namespaces and packets",
            "The XMP packet declares Dublin Core, PDF and XMP namespaces.",
            "XMP namespaces",
            "The document metadata declares multiple XMP namespaces and properties.",
            "A processor may interpret namespaced metadata differently.",
            references=("ISO 16684-1:2019",),
            tags=("xmp", "namespaces"),
        ),
        generate=_generate_namespaces,
        validate_features=_combine(
            "PDF-METADATA-002",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-002"),
            check_metadata_xml_valid,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-METADATA-003",
            "XMP XML entity fixture",
            "The XMP packet contains an inert internal entity declaration.",
            "XML entity handling",
            "The document contains XMP with an internal entity that expands to a marker.",
            "An XML parser may expand or reject the entity according to policy.",
            references=("XML 1.0",),
            tags=("xml", "entity"),
            notes=("The entity resolves to inert text and references no external resource.",),
        ),
        generate=_generate_entity,
        validate_features=_combine(
            "PDF-METADATA-003",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-003"),
            check_metadata_xml_valid,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-METADATA-004",
            "Malformed XML metadata",
            "The XMP metadata stream contains intentionally unclosed XML.",
            "malformed XMP",
            "The document contains a structurally valid /Metadata stream with invalid XML.",
            "A processor may reject, repair or ignore the malformed metadata packet.",
            safety=SafetyClassification.MALFORMED_FEATURE,
            references=("ISO 16684-1:2019",),
            tags=("xml", "malformed"),
        ),
        generate=_generate_malformed,
        validate_features=_combine(
            "PDF-METADATA-004",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-004"),
            check_metadata_xml_invalid,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-METADATA-005",
            "XMP metadata encoding variation",
            "The XMP packet uses a UTF-8 declaration and numeric character references.",
            "XMP character encoding",
            "The document contains XMP with numeric character references.",
            "A processor may decode character references differently from literal text.",
            references=("XML 1.0",),
            tags=("xml", "encoding"),
        ),
        generate=_generate_encoding,
        validate_features=_combine(
            "PDF-METADATA-005",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-005"),
            check_metadata_xml_valid,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-METADATA-006",
            "XML namespace inconsistency",
            "A Dublin Core prefix is bound to a deliberately incorrect namespace URI.",
            "XML namespace handling",
            "The document contains well-formed XMP with an inconsistent namespace binding.",
            "A processor may ignore or misinterpret the namespaced property.",
            references=("XML Namespaces 1.0",),
            tags=("xml", "namespaces"),
        ),
        generate=_generate_namespace_mismatch,
        validate_features=_combine(
            "PDF-METADATA-006",
            lambda loaded: check_metadata(loaded, "PDF-METADATA-006"),
            check_metadata_xml_valid,
        ),
    ),
)
