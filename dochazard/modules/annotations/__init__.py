from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfString
from dochazard.generators.builder import create_module_document
from dochazard.generators.helpers import (
    appearance_stream,
    file_attachment_annotation,
    free_text_annotation,
    link_annotation,
    text_annotation,
)
from dochazard.modules.checks import (
    check_annotation_appearance,
    check_annotation_subtype,
    check_embedded_file,
    check_form,
    check_malformed_annotation,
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

_CATEGORY = ModuleCategory.ANNOTATIONS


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


def _generate_link(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-001"
    assembly = create_module_document(
        module_id,
        "Link annotation",
        "A link annotation is present without an action dictionary.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        link_annotation((72, 680, 320, 710), contents="DocHazard inert link"),
    )
    return assembly.finish()


def _generate_text(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-002"
    assembly = create_module_document(
        module_id,
        "Text annotation",
        "A text annotation carries harmless review contents.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        text_annotation((72, 680, 96, 704), "DocHazard text annotation fixture"),
    )
    return assembly.finish()


def _generate_file_attachment(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-003"
    assembly = create_module_document(
        module_id,
        "File attachment annotation",
        "A file attachment annotation references a harmless embedded text file.",
        seed=context.seed,
    )
    filespec_ref, _ = assembly.add_embedded_file(
        "dochazard-annotation.txt",
        b"DocHazard file attachment fixture.\n",
        mime_type="text/plain",
        description="Harmless file attachment annotation fixture",
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        file_attachment_annotation(
            (72, 680, 96, 704),
            filespec_ref,
            contents="DocHazard embedded attachment",
        ),
    )
    return assembly.finish()


def _generate_widget(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-004"
    assembly = create_module_document(
        module_id,
        "Widget annotation",
        "A widget annotation is associated with an AcroForm text field.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_form_field(
        page_ref,
        "dochazard_widget",
        value="widget fixture",
        rect=(72, 620, 320, 650),
    )
    return assembly.finish()


def _generate_appearance(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-005"
    assembly = create_module_document(
        module_id,
        "Appearance stream",
        "A FreeText annotation has a normal appearance stream.",
        seed=context.seed,
    )
    appearance_ref = assembly.add_object(
        appearance_stream(
            b"BT /Helv 10 Tf 0 0 Td (DocHazard appearance stream) Tj ET",
        )
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        free_text_annotation(
            (72, 680, 320, 710),
            "DocHazard appearance stream fixture",
            appearance=appearance_ref,
        ),
    )
    return assembly.finish()


def _generate_malformed(context: ModuleContext) -> bytes:
    module_id = "PDF-ANNOTATION-006"
    assembly = create_module_document(
        module_id,
        "Malformed annotation structure",
        "A text annotation uses a string instead of the required rectangle array.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    annotation = text_annotation((72, 680, 96, 704), "DocHazard malformed annotation fixture")
    annotation[b"Rect"] = PdfString.from_text("not-a-rectangle")
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardMalformed", PdfString.from_text("annotation-rect"))
    return assembly.finish()


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-001",
            "Link annotation",
            "A link annotation is present without an action dictionary.",
            "annotation /Subtype /Link",
            "The first page contains a /Link annotation.",
            "A reader may render or activate the annotation hotspot.",
            references=("ISO 32000-2:2020 12.5.6.5",),
        ),
        generate=_generate_link,
        validate_features=_combine(
            "PDF-ANNOTATION-001",
            lambda loaded: check_annotation_subtype(loaded, "Link"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-002",
            "Text annotation",
            "A text annotation carries harmless review contents.",
            "annotation /Subtype /Text",
            "The first page contains a /Text annotation with /Contents.",
            "A reader may display the annotation contents in a popup.",
            references=("ISO 32000-2:2020 12.5.6.4",),
        ),
        generate=_generate_text,
        validate_features=_combine(
            "PDF-ANNOTATION-002",
            lambda loaded: check_annotation_subtype(loaded, "Text"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-003",
            "File attachment annotation",
            "A file attachment annotation references a harmless embedded text file.",
            "annotation /Subtype /FileAttachment and /FS",
            "The document contains a /FileAttachment annotation and an embedded file.",
            "A reader may offer the embedded file for extraction when activated.",
            references=("ISO 32000-2:2020 12.5.6.11",),
            tags=("embedded-content",),
        ),
        generate=_generate_file_attachment,
        validate_features=_combine(
            "PDF-ANNOTATION-003",
            lambda loaded: check_annotation_subtype(loaded, "FileAttachment"),
            lambda loaded: check_embedded_file(loaded, "dochazard-annotation.txt"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-004",
            "Widget annotation",
            "A widget annotation is associated with an AcroForm text field.",
            "annotation /Subtype /Widget and AcroForm field",
            "The first page contains a /Widget annotation listed in /AcroForm /Fields.",
            "A reader may treat the widget as an interactive form control.",
            references=("ISO 32000-2:2020 12.5.6.19",),
            tags=("forms",),
        ),
        generate=_generate_widget,
        validate_features=_combine(
            "PDF-ANNOTATION-004",
            lambda loaded: check_annotation_subtype(loaded, "Widget"),
            lambda loaded: check_form(loaded, field_name="dochazard_widget"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-005",
            "Appearance stream",
            "A FreeText annotation has a normal appearance stream.",
            "annotation /AP /N stream",
            "The document contains an annotation whose /AP /N resolves to a stream.",
            "A reader may parse and render the supplied appearance stream.",
            references=("ISO 32000-2:2020 12.5.5",),
        ),
        generate=_generate_appearance,
        validate_features=_combine(
            "PDF-ANNOTATION-005",
            lambda loaded: check_annotation_subtype(loaded, "FreeText"),
            check_annotation_appearance,
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ANNOTATION-006",
            "Malformed annotation structure",
            "A text annotation uses a string instead of the required rectangle array.",
            "annotation /Rect type confusion",
            "The document contains a structurally valid annotation with a non-array /Rect.",
            "A reader may reject, repair or misinterpret the malformed annotation.",
            safety=SafetyClassification.MALFORMED_FEATURE,
            references=("ISO 32000-2:2020 12.5.2",),
            tags=("malformed",),
        ),
        generate=_generate_malformed,
        validate_features=_combine(
            "PDF-ANNOTATION-006",
            check_malformed_annotation,
        ),
    ),
)
