from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfDictionary, PdfName, PdfString
from dochazard.generators.builder import create_module_document
from dochazard.generators.helpers import (
    goto_action,
    gotor_action,
    import_data_action,
    launch_action,
    link_annotation,
    named_action,
    submit_form_action,
    uri_action,
)
from dochazard.modules.checks import (
    check_annotation_action,
    check_annotation_subtype,
    check_module_marker,
    check_open_action,
    check_page_additional_action,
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

_CATEGORY = ModuleCategory.ACTIONS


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


def _target(context: ModuleContext, suffix: str) -> str:
    if context.external_target:
        return context.external_target
    return f"https://example.invalid/dochazard/{suffix}"


def _manifest(
    module_id: str,
    name: str,
    description: str,
    target_feature: str,
    expected_document_behavior: str,
    expected_security_behavior: str,
    *,
    safety: SafetyClassification = SafetyClassification.CONTROLLED,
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


def _generate_uri(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-001"
    assembly = create_module_document(
        module_id,
        "URI action annotation",
        "A link annotation carries a URI action targeting an inert reserved domain.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    annotation = link_annotation(
        (72, 680, 320, 710),
        action_dictionary=uri_action(_target(context, "action-uri")),
        contents="DocHazard URI action test",
    )
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("URI"))
    return assembly.finish()


def _generate_launch(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-002"
    assembly = create_module_document(
        module_id,
        "Launch action annotation",
        "A link annotation carries a Launch action with an inert relative filename.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    target = context.parameters.get("launch_target", "dochazard-inert-launch-target.txt")
    annotation = link_annotation(
        (72, 680, 320, 710),
        action_dictionary=launch_action(target),
        contents="DocHazard inert launch target",
    )
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("Launch"))
    return assembly.finish()


def _generate_named(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-003"
    assembly = create_module_document(
        module_id,
        "Named action",
        "The catalog OpenAction uses the harmless NextPage named action.",
        seed=context.seed,
    )
    assembly.set_catalog_entry("OpenAction", named_action("NextPage"))
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("Named"))
    return assembly.finish()


def _generate_goto(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-004"
    assembly = create_module_document(
        module_id,
        "GoTo action",
        "A link annotation jumps to the first page using a GoTo action.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    annotation = link_annotation(
        (72, 680, 320, 710),
        action_dictionary=goto_action(page_ref),
        contents="DocHazard local GoTo target",
    )
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("GoTo"))
    return assembly.finish()


def _generate_gotor(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-005"
    assembly = create_module_document(
        module_id,
        "GoToR action",
        "A link annotation references a remote PDF filename without opening it.",
        seed=context.seed,
    )
    target = context.parameters.get("remote_document", "dochazard-remote-target.pdf")
    filespec = PdfDictionary(
        {
            b"Type": PdfName(b"Filespec"),
            b"F": PdfString.from_text(target),
            b"UF": PdfString.from_text(target),
        }
    )
    page_ref = assembly.page_refs[0]
    annotation = link_annotation(
        (72, 680, 320, 710),
        action_dictionary=gotor_action(filespec),
        contents="DocHazard remote GoToR target",
    )
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("GoToR"))
    return assembly.finish()


def _generate_submit_form(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-006"
    assembly = create_module_document(
        module_id,
        "SubmitForm action",
        "A form field carries a SubmitForm action targeting an explicit test URL.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    field_ref = assembly.add_form_field(
        page_ref,
        "dochazard_submit",
        value="controlled form value",
        rect=(72, 620, 320, 650),
    )
    field = assembly.document.object(field_ref).value
    if isinstance(field, PdfDictionary):
        field[b"AA"] = PdfDictionary({b"K": submit_form_action(_target(context, "action-submit"))})
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("SubmitForm"))
    return assembly.finish()


def _generate_import_data(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-007"
    assembly = create_module_document(
        module_id,
        "ImportData action",
        "A link annotation imports an inert FDF filename through an ImportData action.",
        seed=context.seed,
    )
    target = context.parameters.get("import_data_target", "dochazard-import-data.fdf")
    page_ref = assembly.page_refs[0]
    annotation = link_annotation(
        (72, 680, 320, 710),
        action_dictionary=import_data_action(target),
        contents="DocHazard inert ImportData target",
    )
    assembly.add_annotation(page_ref, annotation)
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("ImportData"))
    return assembly.finish()


def _generate_additional_action(context: ModuleContext) -> bytes:
    module_id = "PDF-ACTION-008"
    assembly = create_module_document(
        module_id,
        "Page additional action",
        "The page dictionary carries an open-page additional action with an inert URI.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    page = assembly.page_dict(page_ref)
    page[b"AA"] = PdfDictionary({b"O": uri_action(_target(context, "action-page-open"))})
    assembly.set_info_entry("DocHazardAction", PdfString.from_text("AdditionalActions"))
    return assembly.finish()


def _validate_submit(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    from dochazard.modules.checks import check_form

    return check_form(loaded, field_name="dochazard_submit")


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-ACTION-001",
            "URI action annotation",
            "A link annotation carries a URI action targeting an inert reserved domain.",
            "annotation action dictionary",
            "The document contains a /Link annotation with /A /S /URI.",
            "A reader may display or follow the URI when the annotation is activated.",
            safety=SafetyClassification.CONTROLLED,
            external=ExternalInteraction.OPTIONAL,
            references=("ISO 32000-2:2020 12.6.4.7",),
        ),
        generate=_generate_uri,
        validate_features=_combine(
            "PDF-ACTION-001",
            lambda loaded: check_annotation_action(loaded, "URI"),
            lambda loaded: check_annotation_subtype(loaded, "Link", require_action=True),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-002",
            "Launch action annotation",
            "A link annotation carries a Launch action with an inert relative filename.",
            "Launch action dictionary",
            "The document contains a /Link annotation with /A /S /Launch.",
            "A reader may attempt to resolve the inert filename if the action is activated.",
            safety=SafetyClassification.CONTROLLED,
            references=("ISO 32000-2:2020 12.6.4.5",),
            notes=("The target is a relative filename, not an executable command.",),
        ),
        generate=_generate_launch,
        validate_features=_combine(
            "PDF-ACTION-002",
            lambda loaded: check_annotation_action(loaded, "Launch"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-003",
            "Named action",
            "The catalog OpenAction uses the harmless NextPage named action.",
            "catalog /OpenAction named action",
            "The document catalog contains /OpenAction /S /Named /N /NextPage.",
            "A reader may navigate to the next page when the document opens.",
            safety=SafetyClassification.PASSIVE,
            references=("ISO 32000-2:2020 12.6.4.11",),
        ),
        generate=_generate_named,
        validate_features=_combine(
            "PDF-ACTION-003",
            lambda loaded: check_open_action(loaded, "Named"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-004",
            "GoTo action",
            "A link annotation jumps to the first page using a GoTo action.",
            "GoTo action dictionary",
            "The document contains a /Link annotation with /A /S /GoTo.",
            "A reader may change the current page when the annotation is activated.",
            safety=SafetyClassification.PASSIVE,
            references=("ISO 32000-2:2020 12.6.4.3",),
        ),
        generate=_generate_goto,
        validate_features=_combine(
            "PDF-ACTION-004",
            lambda loaded: check_annotation_action(loaded, "GoTo"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-005",
            "GoToR action",
            "A link annotation references a remote PDF filename without opening it.",
            "GoToR action dictionary",
            "The document contains a /Link annotation with /A /S /GoToR.",
            "A reader may attempt to resolve the remote filename when activated.",
            safety=SafetyClassification.CONTROLLED,
            external=ExternalInteraction.OPTIONAL,
            references=("ISO 32000-2:2020 12.6.4.4",),
        ),
        generate=_generate_gotor,
        validate_features=_combine(
            "PDF-ACTION-005",
            lambda loaded: check_annotation_action(loaded, "GoToR"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-006",
            "SubmitForm action",
            "A form field carries a SubmitForm action targeting an explicit test URL.",
            "SubmitForm action dictionary",
            "The document contains an AcroForm widget with /AA /K /S /SubmitForm.",
            "A reader may submit form data to the configured URL when the field is used.",
            safety=SafetyClassification.EXTERNAL_INTERACTION,
            external=ExternalInteraction.OPTIONAL,
            references=("ISO 32000-2:2020 12.6.4.13",),
            notes=("No request is made during generation.",),
        ),
        generate=_generate_submit_form,
        validate_features=_combine("PDF-ACTION-006", _validate_submit),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-007",
            "ImportData action",
            "A link annotation imports an inert FDF filename through an ImportData action.",
            "ImportData action dictionary",
            "The document contains a /Link annotation with /A /S /ImportData.",
            "A reader may attempt to read the inert FDF path when activated.",
            safety=SafetyClassification.CONTROLLED,
            references=("ISO 32000-2:2020 12.6.4.9",),
        ),
        generate=_generate_import_data,
        validate_features=_combine(
            "PDF-ACTION-007",
            lambda loaded: check_annotation_action(loaded, "ImportData"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-ACTION-008",
            "Page additional action",
            "The page dictionary carries an open-page additional action with an inert URI.",
            "page /AA additional actions",
            "The first page contains /AA /O /S /URI.",
            "A reader may process the additional action when the page is opened.",
            safety=SafetyClassification.CONTROLLED,
            external=ExternalInteraction.OPTIONAL,
            references=("ISO 32000-2:2020 12.6.3",),
        ),
        generate=_generate_additional_action,
        validate_features=_combine(
            "PDF-ACTION-008",
            lambda loaded: check_page_additional_action(loaded, "O", "URI"),
        ),
    ),
)
