from __future__ import annotations

from collections.abc import Callable

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import PdfDictionary, PdfName, PdfString
from dochazard.generators.builder import create_module_document
from dochazard.generators.helpers import (
    javascript_action,
    link_annotation,
    named_action,
    set_next_action,
    uri_action,
)
from dochazard.modules.checks import (
    check_action_chain,
    check_annotation_action,
    check_javascript_marker,
    check_module_marker,
    check_name_tree,
    check_open_action,
    check_page_additional_action,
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

_CATEGORY = ModuleCategory.JAVASCRIPT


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
        safety_classification=SafetyClassification.CONTROLLED,
        references=references,
        tags=tags,
        notes=notes,
    )


def _script(module_id: str) -> str:
    return (
        f"app.alert('DocHazard proof of execution: {module_id}');"
        f"console.println('DocHazard {module_id}');"
    )


def _generate_open_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-001"
    assembly = create_module_document(
        module_id,
        "Document OpenAction JavaScript",
        "The catalog OpenAction runs a harmless proof-of-execution script.",
        seed=context.seed,
    )
    assembly.set_catalog_entry("OpenAction", javascript_action(_script(module_id)))
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_names_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-002"
    assembly = create_module_document(
        module_id,
        "Document-level JavaScript name tree",
        "A JavaScript action is registered in the catalog JavaScript name tree.",
        seed=context.seed,
    )
    action = javascript_action(_script(module_id))
    action_ref = assembly.add_object(action)
    assembly.add_name_tree("JavaScript", [("DocHazard", action_ref)])
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_page_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-003"
    assembly = create_module_document(
        module_id,
        "Page-level JavaScript action",
        "The page additional-actions dictionary runs a harmless script on open.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    page = assembly.page_dict(page_ref)
    page[b"AA"] = PdfDictionary({b"O": javascript_action(_script(module_id))})
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_annotation_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-004"
    assembly = create_module_document(
        module_id,
        "Annotation JavaScript action",
        "A link annotation carries a JavaScript action with a harmless script.",
        seed=context.seed,
    )
    page_ref = assembly.page_refs[0]
    assembly.add_annotation(
        page_ref,
        link_annotation(
            (72, 680, 320, 710),
            action_dictionary=javascript_action(_script(module_id)),
            contents="DocHazard JavaScript annotation",
        ),
    )
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_action_chain(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-005"
    assembly = create_module_document(
        module_id,
        "JavaScript action chain",
        "A JavaScript action chains to a named navigation action using /Next.",
        seed=context.seed,
    )
    first = javascript_action(_script(module_id))
    set_next_action(first, named_action("NextPage"))
    assembly.set_catalog_entry("OpenAction", first)
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_encoded_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-006"
    assembly = create_module_document(
        module_id,
        "Hex-encoded JavaScript string",
        "The JavaScript action stores its script as a hexadecimal PDF string.",
        seed=context.seed,
    )
    script = _script(module_id)
    action = PdfDictionary(
        {
            b"S": PdfName(b"JavaScript"),
            b"JS": PdfString.hex(script.encode("utf-8")),
        }
    )
    assembly.set_catalog_entry("OpenAction", action)
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_stream_action(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-007"
    assembly = create_module_document(
        module_id,
        "JavaScript stream action",
        "The JavaScript action stores its script in an indirect stream.",
        seed=context.seed,
    )
    script_ref = assembly.add_stream(
        _script(module_id).encode("utf-8"),
        PdfDictionary({b"Type": PdfName(b"JavaScript")}),
    )
    action = PdfDictionary(
        {
            b"S": PdfName(b"JavaScript"),
            b"JS": script_ref,
        }
    )
    assembly.set_catalog_entry("OpenAction", action)
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


def _generate_alternative_syntax(context: ModuleContext) -> bytes:
    module_id = "PDF-JS-008"
    assembly = create_module_document(
        module_id,
        "Alternative JavaScript syntax",
        "The script uses character-code construction to avoid a plain script literal.",
        seed=context.seed,
    )
    marker = "DocHazard proof of execution: PDF-JS-008"
    encoded = ",".join(str(ord(character)) for character in marker)
    script = f"app.alert(String.fromCharCode({encoded}));"
    first = javascript_action(script)
    set_next_action(
        first,
        uri_action("https://example.invalid/dochazard/js-alternative-syntax"),
    )
    assembly.set_catalog_entry("OpenAction", first)
    assembly.set_info_entry("DocHazardJavaScript", PdfString.from_text(module_id))
    return assembly.finish()


MODULES = (
    Module(
        manifest=_manifest(
            "PDF-JS-001",
            "Document OpenAction JavaScript",
            "The catalog OpenAction runs a harmless proof-of-execution script.",
            "catalog /OpenAction /S /JavaScript",
            "The document catalog contains /OpenAction with a JavaScript action.",
            "A configured viewer may execute the harmless script when the document opens.",
            references=("ISO 32000-2:2020 12.6.4.16",),
            tags=("open-action",),
            notes=("The script only displays a proof-of-execution marker.",),
        ),
        generate=_generate_open_action,
        validate_features=_combine(
            "PDF-JS-001",
            lambda loaded: check_open_action(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-001"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-002",
            "Document-level JavaScript name tree",
            "A JavaScript action is registered in the catalog JavaScript name tree.",
            "catalog /Names /JavaScript",
            "The catalog contains a /Names /JavaScript name tree with an action.",
            "A viewer may register the document-level script for later execution.",
            references=("ISO 32000-2:2020 12.6.4.16",),
            tags=("name-tree",),
        ),
        generate=_generate_names_action,
        validate_features=_combine(
            "PDF-JS-002",
            lambda loaded: check_name_tree(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-002"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-003",
            "Page-level JavaScript action",
            "The page additional-actions dictionary runs a harmless script on open.",
            "page /AA /O /S /JavaScript",
            "The first page contains /AA /O with a JavaScript action.",
            "A viewer may execute the script when the page is opened.",
            references=("ISO 32000-2:2020 12.6.3",),
            tags=("additional-actions",),
        ),
        generate=_generate_page_action,
        validate_features=_combine(
            "PDF-JS-003",
            lambda loaded: check_page_additional_action(loaded, "O", "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-003"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-004",
            "Annotation JavaScript action",
            "A link annotation carries a JavaScript action with a harmless script.",
            "annotation action /S /JavaScript",
            "The first page contains an annotation with a JavaScript action.",
            "A viewer may execute the script when the annotation is activated.",
            references=("ISO 32000-2:2020 12.6.4.16",),
            tags=("annotation",),
        ),
        generate=_generate_annotation_action,
        validate_features=_combine(
            "PDF-JS-004",
            lambda loaded: check_annotation_action(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-004"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-005",
            "JavaScript action chain",
            "A JavaScript action chains to a named navigation action using /Next.",
            "action /Next chain",
            "The catalog OpenAction is a JavaScript action with a /Next action.",
            "A viewer may process the chained action after the script completes.",
            references=("ISO 32000-2:2020 12.6.2",),
            tags=("action-chain",),
        ),
        generate=_generate_action_chain,
        validate_features=_combine(
            "PDF-JS-005",
            lambda loaded: check_open_action(loaded, "JavaScript"),
            lambda loaded: check_action_chain(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-005"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-006",
            "Hex-encoded JavaScript string",
            "The JavaScript action stores its script as a hexadecimal PDF string.",
            "action /JS hexadecimal string",
            "The catalog OpenAction contains a hexadecimal JavaScript string.",
            "A viewer may decode and execute the script when the document opens.",
            references=("ISO 32000-2:2020 7.3.4.3",),
            tags=("encoding",),
        ),
        generate=_generate_encoded_action,
        validate_features=_combine(
            "PDF-JS-006",
            lambda loaded: check_open_action(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-006"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-007",
            "JavaScript stream action",
            "The JavaScript action stores its script in an indirect stream.",
            "action /JS stream",
            "The catalog OpenAction /JS is an indirect stream object.",
            "A viewer may read and execute the stream script when the document opens.",
            references=("ISO 32000-2:2020 12.6.4.16",),
            tags=("stream",),
        ),
        generate=_generate_stream_action,
        validate_features=_combine(
            "PDF-JS-007",
            lambda loaded: check_open_action(loaded, "JavaScript"),
            lambda loaded: check_javascript_marker(loaded, "PDF-JS-007"),
        ),
    ),
    Module(
        manifest=_manifest(
            "PDF-JS-008",
            "Alternative JavaScript syntax",
            "The script uses character-code construction to avoid a plain script literal.",
            "JavaScript string construction",
            "The catalog OpenAction contains a script built with String.fromCharCode.",
            "A viewer may execute the equivalent script when the document opens.",
            references=("ISO 32000-2:2020 12.6.4.16",),
            tags=("syntax-variation",),
        ),
        generate=_generate_alternative_syntax,
        validate_features=_combine(
            "PDF-JS-008",
            lambda loaded: check_open_action(loaded, "JavaScript"),
            lambda loaded: check_action_chain(loaded, "JavaScript"),
        ),
    ),
)
