from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfArray, PdfDictionary, PdfName, PdfString
from dochazard.generators.builder import create_module_document
from dochazard.generators.helpers import (
    file_attachment_annotation,
    utf16be_hex_string,
)
from dochazard.modules.checks import (
    check_associated_file,
    check_embedded_file,
    check_malformed_embedded,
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

_CATEGORY = ModuleCategory.EMBEDDED_CONTENT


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
    )


def _generate_embedded_files(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-001"
    assembly = create_module_document(
        module_id,
        "EmbeddedFiles name tree",
        "A harmless text file is exposed through the catalog EmbeddedFiles name tree.",
        seed=context.seed,
    )
    assembly.add_embedded_file(
        "dochazard-embedded.txt",
        b"DocHazard embedded file fixture.\n",
        mime_type="text/plain",
        description="Harmless embedded text fixture",
    )
    return assembly.finish()


def _generate_file_attachment(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-002"
    assembly = create_module_document(
        module_id,
        "File attachment annotation",
        "A file attachment annotation exposes a harmless embedded text file.",
        seed=context.seed,
    )
    filespec_ref, _ = assembly.add_embedded_file(
        "dochazard-attachment.txt",
        b"DocHazard file attachment fixture.\n",
        mime_type="text/plain",
        description="Harmless attachment fixture",
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        file_attachment_annotation(
            (72, 680, 96, 704),
            filespec_ref,
            contents="DocHazard attachment annotation",
        ),
    )
    return assembly.finish()


def _generate_associated_files(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-003"
    assembly = create_module_document(
        module_id,
        "Associated files",
        "A harmless embedded file is listed in the catalog /AF array.",
        seed=context.seed,
    )
    filespec_ref, _ = assembly.add_embedded_file(
        "dochazard-associated.txt",
        b"DocHazard associated file fixture.\n",
        mime_type="text/plain",
        description="Harmless associated file fixture",
    )
    assembly.set_catalog_entry("AF", PdfArray([filespec_ref]))
    return assembly.finish()


def _generate_mime_variations(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-004"
    assembly = create_module_document(
        module_id,
        "Embedded file MIME type variations",
        "Two embedded files use different MIME type names.",
        seed=context.seed,
    )
    assembly.add_embedded_file(
        "dochazard-text.txt",
        b"DocHazard text fixture.\n",
        mime_type="text/plain",
        description="Text MIME fixture",
    )
    assembly.add_embedded_file(
        "dochazard-blob.bin",
        b"\x00\x01\x02DocHazard binary fixture\xff\n",
        mime_type="application/octet-stream",
        description="Binary MIME fixture",
    )
    return assembly.finish()


def _generate_filename_encoding(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-005"
    assembly = create_module_document(
        module_id,
        "Embedded filename encoding",
        "An embedded file uses a UTF-16BE hexadecimal /UF filename.",
        seed=context.seed,
    )
    stream_ref = assembly.add_stream(
        b"DocHazard Unicode filename fixture.\n",
        PdfDictionary(
            {
                b"Type": PdfName(b"EmbeddedFile"),
                b"Subtype": PdfName(b"text/plain"),
            }
        ),
    )
    filespec = PdfDictionary(
        {
            b"Type": PdfName(b"Filespec"),
            b"F": PdfString.from_text("dochazard-unicode.txt"),
            b"UF": utf16be_hex_string("DocHazard-unicode-fixture.txt"),
            b"EF": PdfDictionary({b"F": stream_ref}),
            b"Desc": PdfString.from_text("Unicode filename fixture"),
        }
    )
    filespec_ref = assembly.add_object(filespec)
    assembly.add_name_tree("EmbeddedFiles", [("dochazard-unicode.txt", filespec_ref)])
    return assembly.finish()


def _generate_malformed(context: ModuleContext) -> bytes:
    module_id = "PDF-EMBED-006"
    assembly = create_module_document(
        module_id,
        "Malformed embedded content reference",
        "An embedded file specification omits the required /EF /F stream reference.",
        seed=context.seed,
    )
    filespec = PdfDictionary(
        {
            b"Type": PdfName(b"Filespec"),
            b"F": PdfString.from_text("dochazard-malformed.txt"),
            b"UF": PdfString.from_text("dochazard-malformed.txt"),
            b"EF": PdfDictionary({b"Other": PdfString.from_text("not-a-stream")}),
        }
    )
    filespec_ref = assembly.add_object(filespec)
    assembly.add_name_tree("EmbeddedFiles", [("dochazard-malformed.txt", filespec_ref)])
    assembly.set_info_entry("DocHazardMalformed", PdfString.from_text("embedded-file"))
    return assembly.finish()


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-EMBED-001",
            "EmbeddedFiles name tree",
            "A harmless text file is exposed through the catalog EmbeddedFiles name tree.",
            "catalog /Names /EmbeddedFiles",
            "The document contains an EmbeddedFiles name tree and embedded stream.",
            "A reader may offer the embedded file for extraction or inspection.",
            references=("ISO 32000-2:2020 7.11.4",),
            tags=("name-tree",),
        ),
        generate=_generate_embedded_files,
        validate_features=_combine(
            "PDF-EMBED-001",
            lambda loaded: check_embedded_file(loaded, "dochazard-embedded.txt"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-EMBED-002",
            "File attachment annotation",
            "A file attachment annotation exposes a harmless embedded text file.",
            "annotation /Subtype /FileAttachment",
            "The document contains a file attachment annotation and embedded stream.",
            "A reader may offer the attached file for extraction when activated.",
            references=("ISO 32000-2:2020 12.5.6.11",),
            tags=("annotation",),
        ),
        generate=_generate_file_attachment,
        validate_features=_combine(
            "PDF-EMBED-002",
            lambda loaded: check_embedded_file(loaded, "dochazard-attachment.txt"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-EMBED-003",
            "Associated files",
            "A harmless embedded file is listed in the catalog /AF array.",
            "catalog /AF associated files",
            "The catalog contains an /AF array referencing a filespec.",
            "A reader may treat the embedded file as associated document content.",
            references=("ISO 32000-2:2020 14.13",),
            tags=("associated-files",),
        ),
        generate=_generate_associated_files,
        validate_features=_combine(
            "PDF-EMBED-003",
            lambda loaded: check_embedded_file(loaded, "dochazard-associated.txt"),
            check_associated_file,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-EMBED-004",
            "Embedded file MIME type variations",
            "Two embedded files use different MIME type names.",
            "embedded file /Subtype MIME names",
            "The document contains text/plain and application/octet-stream embedded files.",
            "A reader may route or render embedded content differently by MIME type.",
            references=("ISO 32000-2:2020 7.11.4",),
            tags=("mime",),
        ),
        generate=_generate_mime_variations,
        validate_features=_combine(
            "PDF-EMBED-004",
            lambda loaded: check_embedded_file(loaded, "dochazard-text.txt"),
            lambda loaded: check_embedded_file(loaded, "dochazard-blob.bin"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-EMBED-005",
            "Embedded filename encoding",
            "An embedded file uses a UTF-16BE hexadecimal /UF filename.",
            "filespec /UF hexadecimal string",
            "The EmbeddedFiles tree contains a filespec with a UTF-16BE /UF string.",
            "A reader may decode the Unicode filename differently from the ASCII /F name.",
            references=("ISO 32000-2:2020 7.9.2.2",),
            tags=("encoding", "filename"),
        ),
        generate=_generate_filename_encoding,
        validate_features=_combine(
            "PDF-EMBED-005",
            lambda loaded: check_embedded_file(loaded, "dochazard-unicode.txt"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-EMBED-006",
            "Malformed embedded content reference",
            "An embedded file specification omits the required /EF /F stream reference.",
            "filespec /EF type confusion",
            "The document contains a structurally valid filespec with no /EF /F stream.",
            "A reader may reject, repair or ignore the malformed embedded content.",
            safety=SafetyClassification.MALFORMED_FEATURE,
            references=("ISO 32000-2:2020 7.11.3",),
            tags=("malformed",),
        ),
        generate=_generate_malformed,
        validate_features=_combine("PDF-EMBED-006", check_malformed_embedded),
    ),
)
