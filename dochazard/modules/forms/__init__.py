from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfArray, PdfDictionary, PdfName, PdfNumber, PdfString
from dochazard.generators.builder import create_module_document
from dochazard.generators.helpers import javascript_action, submit_form_action
from dochazard.modules.checks import (
    check_annotation_action,
    check_annotation_subtype,
    check_form,
    check_javascript_marker,
    check_malformed_form,
    check_module_marker,
    check_xfa,
)
from dochazard.modules.manifest import (
    ExternalInteraction,
    FeatureValidator,
    Module,
    ModuleCategory,
    ModuleCheck,
    ModuleContext,
    ModuleManifest,
    SafetyClassification,
)

__all__ = ["MODULES"]

_CATEGORY = ModuleCategory.FORMS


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
    external: ExternalInteraction = ExternalInteraction.NONE,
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
        external_interaction=external,
        references=references,
        tags=tags,
        notes=notes,
    )


def _append_field(assembly: object, field_ref: object) -> None:
    from dochazard.generators.builder import DocumentAssembly

    if not isinstance(assembly, DocumentAssembly):
        raise TypeError("assembly must be a DocumentAssembly")
    form = assembly.ensure_acroform()
    fields = form.get("Fields")
    if not isinstance(fields, PdfArray):
        fields = PdfArray([])
        form[b"Fields"] = fields
    fields.append(field_ref)


def _generate_text_field(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-001"
    assembly = create_module_document(
        module_id,
        "AcroForm text field",
        "A basic AcroForm text field is present with a widget annotation.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_form_field(
        page_ref,
        "dochazard_text",
        value="controlled text",
        rect=(72, 600, 340, 630),
    )
    return assembly.finish()


def _generate_field_action(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-002"
    assembly = create_module_document(
        module_id,
        "Form field JavaScript action",
        "A text field carries a harmless keystroke JavaScript action.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    field_ref = assembly.add_form_field(
        page_ref,
        "dochazard_action_field",
        value="field action",
        rect=(72, 600, 340, 630),
    )
    field = assembly.document.object(field_ref).value
    if isinstance(field, PdfDictionary):
        field[b"AA"] = PdfDictionary(
            {b"K": javascript_action("app.alert('DocHazard proof of execution: PDF-FORM-002');")}
        )
    return assembly.finish()


def _generate_submit_field(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-003"
    assembly = create_module_document(
        module_id,
        "Form submission configuration",
        "A text field carries a SubmitForm action targeting an inert test URL.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    target = context.external_target or "https://example.invalid/dochazard/form-submit"
    field_ref = assembly.add_form_field(
        page_ref,
        "dochazard_submit_field",
        value="submission fixture",
        rect=(72, 600, 340, 630),
    )
    field = assembly.document.object(field_ref).value
    if isinstance(field, PdfDictionary):
        field[b"A"] = submit_form_action(target)
    return assembly.finish()


def _generate_xfa(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-004"
    assembly = create_module_document(
        module_id,
        "XFA packet structure",
        "An AcroForm contains an XFA XML packet stream.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_form_field(
        page_ref,
        "dochazard_xfa_field",
        value="XFA fixture",
        rect=(72, 600, 340, 630),
    )
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/">'
        b'<template><subform name="dochazard">'
        b'<field name="PDF-FORM-004"/>'
        b"</subform></template>"
        b'<xfa:datasets xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/">'
        b"<xfa:data><docHazard>controlled</docHazard></xfa:data>"
        b"</xfa:datasets></xdp:xdp>"
    )
    xfa_ref = assembly.add_stream(
        xml,
        PdfDictionary({b"Type": PdfName(b"EmbeddedFile")}),
    )
    form = assembly.ensure_acroform()
    form[b"XFA"] = xfa_ref
    assembly.set_info_entry("DocHazardXFA", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_widget_association(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-005"
    assembly = create_module_document(
        module_id,
        "Field and widget association",
        "A form field is associated with a separate widget annotation through /Kids.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    field = PdfDictionary(
        {
            b"FT": PdfName(b"Tx"),
            b"T": PdfString.from_text("dochazard_associated"),
            b"V": PdfString.from_text("associated widget"),
            b"Ff": PdfNumber(0),
        }
    )
    field_ref = assembly.add_object(field)
    widget = PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"Widget"),
            b"Rect": PdfArray([PdfNumber(72), PdfNumber(600), PdfNumber(340), PdfNumber(630)]),
            b"F": PdfNumber(4),
            b"Parent": field_ref,
        }
    )
    widget_ref = assembly.add_annotation(page_ref, widget)
    field[b"Kids"] = PdfArray([widget_ref])
    _append_field(assembly, field_ref)
    return assembly.finish()


def _generate_malformed(context: ModuleContext) -> bytes:
    module_id = "PDF-FORM-006"
    assembly = create_module_document(
        module_id,
        "Malformed form structure",
        "An AcroForm field omits the required /T and /FT entries.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    widget = PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"Widget"),
            b"Rect": PdfArray([PdfNumber(72), PdfNumber(600), PdfNumber(340), PdfNumber(630)]),
            b"F": PdfNumber(4),
        }
    )
    widget_ref = assembly.add_annotation(page_ref, widget)
    _append_field(assembly, widget_ref)
    assembly.set_info_entry("DocHazardMalformed", PdfString.from_text("form-field"))
    return assembly.finish()


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-FORM-001",
            "AcroForm text field",
            "A basic AcroForm text field is present with a widget annotation.",
            "AcroForm /Fields and /Widget",
            "The catalog contains /AcroForm with one text field and widget.",
            "A reader may expose the field as an interactive text input.",
            references=("ISO 32000-2:2020 12.7",),
            tags=("acroform",),
        ),
        generate=_generate_text_field,
        validate_features=_combine(
            "PDF-FORM-001",
            lambda loaded: check_form(loaded, field_name="dochazard_text"),
            lambda loaded: check_annotation_subtype(loaded, "Widget"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-FORM-002",
            "Form field JavaScript action",
            "A text field carries a harmless keystroke JavaScript action.",
            "field /AA /K /S /JavaScript",
            "The form widget contains an additional-actions keystroke script.",
            "A configured viewer may execute the harmless script during field input.",
            references=("ISO 32000-2:2020 12.6.3",),
            tags=("acroform", "javascript"),
            notes=("The script only displays a proof-of-execution marker.",),
        ),
        generate=_generate_field_action,
        validate_features=_combine(
            "PDF-FORM-002",
            lambda loaded: check_form(loaded, field_name="dochazard_action_field"),
            lambda loaded: check_javascript_marker(loaded, "PDF-FORM-002"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-FORM-003",
            "Form submission configuration",
            "A text field carries a SubmitForm action targeting an inert test URL.",
            "field /A /S /SubmitForm",
            "The form field contains a SubmitForm action dictionary.",
            "A reader may submit the form to the explicit URL when the field is used.",
            safety=SafetyClassification.EXTERNAL_INTERACTION,
            external=ExternalInteraction.OPTIONAL,
            references=("ISO 32000-2:2020 12.6.4.13",),
            tags=("acroform", "submit-form"),
            notes=("No request is made during generation.",),
        ),
        generate=_generate_submit_field,
        validate_features=_combine(
            "PDF-FORM-003",
            lambda loaded: check_form(loaded, field_name="dochazard_submit_field"),
            lambda loaded: check_annotation_action(loaded, "SubmitForm"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-FORM-004",
            "XFA packet structure",
            "An AcroForm contains an XFA XML packet stream.",
            "AcroForm /XFA XML packet",
            "The catalog AcroForm contains /XFA resolving to a stream.",
            "A reader with XFA support may parse the XML form packet.",
            references=("ISO 32000-2:2020 12.7.8",),
            tags=("xfa", "xml"),
        ),
        generate=_generate_xfa,
        validate_features=_combine("PDF-FORM-004", check_xfa),
    ),
    Module(
        manifest=_manifest(
            "PDF-FORM-005",
            "Field and widget association",
            "A form field is associated with a separate widget annotation through /Kids.",
            "field /Kids and widget /Parent",
            "The AcroForm contains a field whose /Kids references a widget annotation.",
            "A reader may bind the widget to the field and render the control.",
            references=("ISO 32000-2:2020 12.7.3.2",),
            tags=("acroform", "widget"),
        ),
        generate=_generate_widget_association,
        validate_features=_combine(
            "PDF-FORM-005",
            lambda loaded: check_form(loaded, field_name="dochazard_associated"),
            lambda loaded: check_annotation_subtype(loaded, "Widget"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-FORM-006",
            "Malformed form structure",
            "An AcroForm field omits the required /T and /FT entries.",
            "AcroForm field type confusion",
            "The document contains a structurally valid AcroForm with a malformed field.",
            "A reader may reject or repair the incomplete form field.",
            safety=SafetyClassification.MALFORMED_FEATURE,
            references=("ISO 32000-2:2020 12.7.3",),
            tags=("acroform", "malformed"),
        ),
        generate=_generate_malformed,
        validate_features=_combine("PDF-FORM-006", check_malformed_form),
    ),
)
