from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterator
from typing import Any

from dochazard.core.loader import LoadedPdf
from dochazard.core.objects import (
    PdfArray,
    PdfDictionary,
    PdfName,
    PdfObject,
    PdfReference,
    PdfStream,
    PdfString,
)
from dochazard.modules.manifest import ModuleCheck

__all__ = [
    "acroform",
    "all_annotation_dicts",
    "all_page_dicts",
    "catalog",
    "check",
    "check_action_chain",
    "check_annotation_action",
    "check_annotation_appearance",
    "check_annotation_subtype",
    "check_associated_file",
    "check_catalog_entry",
    "check_embedded_file",
    "check_form",
    "check_javascript_marker",
    "check_malformed_annotation",
    "check_malformed_embedded",
    "check_malformed_form",
    "check_metadata",
    "check_metadata_xml_invalid",
    "check_metadata_xml_valid",
    "check_module_marker",
    "check_name_tree",
    "check_open_action",
    "check_page_additional_action",
    "check_xfa",
    "dereference",
    "field_dicts",
    "info_dictionary",
    "javascript_payloads",
    "metadata_stream",
    "name_tree",
    "stream_bytes",
]


def check(
    condition: bool,
    code: str,
    success: str,
    failure: str,
    *,
    severity: str = "error",
) -> ModuleCheck:
    return ModuleCheck(
        code=code,
        message=success if condition else failure,
        passed=condition,
        severity=severity,
    )


def dereference(loaded: LoadedPdf, value: PdfObject | Any) -> PdfObject | Any:
    if isinstance(value, PdfReference):
        obj = loaded.objects.get(value.object_number)
        if obj is None or obj.generation != value.generation:
            return None
        return obj.value
    return value


def catalog(loaded: LoadedPdf) -> PdfDictionary | None:
    value = dereference(loaded, loaded.root)
    return value if isinstance(value, PdfDictionary) else None


def info_dictionary(loaded: LoadedPdf) -> PdfDictionary | None:
    if loaded.info is None:
        return None
    value = dereference(loaded, loaded.info)
    return value if isinstance(value, PdfDictionary) else None


def catalog_entry(loaded: LoadedPdf, key: str | bytes) -> Any:
    root = catalog(loaded)
    if root is None:
        return None
    return dereference(loaded, root.get(key))


def _walk_pages(
    loaded: LoadedPdf,
    value: PdfObject | Any,
    seen: set[int],
) -> Iterator[PdfDictionary]:
    resolved = dereference(loaded, value)
    if not isinstance(resolved, PdfDictionary):
        return
    reference_key = id(resolved)
    if reference_key in seen:
        return
    seen.add(reference_key)

    type_value = resolved.get("Type")
    if isinstance(type_value, PdfName) and type_value.value == b"Page":
        yield resolved

    kids = resolved.get("Kids")
    if isinstance(kids, PdfArray):
        for kid in kids.items:
            yield from _walk_pages(loaded, kid, seen)


def all_page_dicts(loaded: LoadedPdf) -> list[PdfDictionary]:
    root = catalog(loaded)
    if root is None:
        return []
    pages = root.get("Pages")
    return list(_walk_pages(loaded, pages, set()))


def all_annotation_dicts(loaded: LoadedPdf) -> list[PdfDictionary]:
    annotations: list[PdfDictionary] = []
    for page in all_page_dicts(loaded):
        annots = page.get("Annots")
        if not isinstance(annots, PdfArray):
            continue
        for item in annots.items:
            resolved = dereference(loaded, item)
            if isinstance(resolved, PdfDictionary):
                annotations.append(resolved)
    return annotations


def acroform(loaded: LoadedPdf) -> PdfDictionary | None:
    value = catalog_entry(loaded, "AcroForm")
    return value if isinstance(value, PdfDictionary) else None


def field_dicts(loaded: LoadedPdf) -> list[PdfDictionary]:
    form = acroform(loaded)
    if form is None:
        return []
    fields = form.get("Fields")
    if not isinstance(fields, PdfArray):
        return []
    result: list[PdfDictionary] = []

    def walk(value: PdfObject | Any, seen: set[int]) -> None:
        resolved = dereference(loaded, value)
        if not isinstance(resolved, PdfDictionary):
            return
        marker = id(resolved)
        if marker in seen:
            return
        seen.add(marker)
        result.append(resolved)
        kids = resolved.get("Kids")
        if isinstance(kids, PdfArray):
            for kid in kids.items:
                walk(kid, seen)

    seen: set[int] = set()
    for item in fields.items:
        walk(item, seen)
    return result


def name_tree(loaded: LoadedPdf, key: str | bytes) -> list[tuple[str, PdfObject]]:
    names_value = catalog_entry(loaded, "Names")
    if not isinstance(names_value, PdfDictionary):
        return []
    tree_value = names_value.get(key)
    tree = dereference(loaded, tree_value)
    if not isinstance(tree, PdfDictionary):
        return []
    names = tree.get("Names")
    if not isinstance(names, PdfArray):
        return []
    result: list[tuple[str, PdfObject]] = []
    items = names.items
    for index in range(0, len(items) - 1, 2):
        key_value = items[index]
        if isinstance(key_value, PdfString):
            result.append((key_value.data.decode("utf-8", errors="replace"), items[index + 1]))
    return result


def stream_bytes(loaded: LoadedPdf, value: PdfObject | Any) -> bytes | None:
    resolved = dereference(loaded, value)
    if isinstance(resolved, PdfStream):
        return resolved.data
    return None


def metadata_stream(loaded: LoadedPdf) -> PdfStream | None:
    value = catalog_entry(loaded, "Metadata")
    return value if isinstance(value, PdfStream) else None


def _iter_payloads(value: PdfObject) -> Iterator[PdfObject]:
    yield value
    if isinstance(value, PdfArray):
        for item in value.items:
            yield from _iter_payloads(item)
    elif isinstance(value, PdfDictionary):
        for item in value.entries.values():
            yield from _iter_payloads(item)
    elif isinstance(value, PdfStream):
        yield from _iter_payloads(value.dictionary)


def javascript_payloads(loaded: LoadedPdf) -> list[bytes]:
    payloads: list[bytes] = []
    for obj in loaded.objects.values():
        for candidate in _iter_payloads(obj.value):
            if isinstance(candidate, PdfDictionary):
                js_value = candidate.get("JS")
                if isinstance(js_value, PdfString):
                    payloads.append(js_value.data)
                elif isinstance(js_value, PdfReference):
                    resolved = dereference(loaded, js_value)
                    if isinstance(resolved, (PdfStream, PdfString)):
                        payloads.append(resolved.data)
    return payloads


def check_module_marker(loaded: LoadedPdf, module_id: str) -> tuple[ModuleCheck, ...]:
    info = info_dictionary(loaded)
    marker = info.get("DocHazardModule") if info is not None else None
    actual = marker.data if isinstance(marker, PdfString) else None
    return (
        check(
            actual == module_id.encode("utf-8"),
            "module-marker",
            f"document identifies module {module_id}",
            f"document module marker is {actual!r}, expected {module_id!r}",
        ),
    )


def check_catalog_entry(
    loaded: LoadedPdf,
    key: str | bytes,
    *,
    required: bool = True,
) -> tuple[ModuleCheck, ...]:
    value = catalog_entry(loaded, key)
    present = value is not None
    return (
        check(
            present or not required,
            f"catalog-{str(key).lstrip('/')}",
            f"catalog entry /{str(key).lstrip('/')} is present",
            f"catalog entry /{str(key).lstrip('/')} is missing",
        ),
    )


def check_annotation_subtype(
    loaded: LoadedPdf,
    subtype: str,
    *,
    require_action: bool = False,
) -> tuple[ModuleCheck, ...]:
    annotations = all_annotation_dicts(loaded)
    wanted = subtype.encode("ascii")
    matches = []
    for annotation in annotations:
        candidate = annotation.get("Subtype")
        if isinstance(candidate, PdfName) and candidate.value == wanted:
            if require_action and annotation.get("A") is None:
                continue
            matches.append(annotation)
    return (
        check(
            bool(matches),
            f"annotation-{subtype.lower()}",
            f"found /{subtype} annotation",
            f"no /{subtype} annotation was found",
        ),
    )


def check_annotation_appearance(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    found = False
    for annotation in all_annotation_dicts(loaded):
        appearance = annotation.get("AP")
        if isinstance(appearance, PdfDictionary):
            normal = dereference(loaded, appearance.get("N"))
            if isinstance(normal, PdfStream):
                found = True
                break
    return (
        check(
            found,
            "annotation-appearance-stream",
            "found annotation with a normal appearance stream",
            "no annotation with a normal appearance stream was found",
        ),
    )


def check_annotation_action(
    loaded: LoadedPdf,
    action_kind: str,
) -> tuple[ModuleCheck, ...]:
    wanted = action_kind.encode("ascii")
    found = False
    for annotation in all_annotation_dicts(loaded):
        action_value = annotation.get("A")
        resolved = dereference(loaded, action_value)
        if not isinstance(resolved, PdfDictionary):
            continue
        kind = resolved.get("S")
        if isinstance(kind, PdfName) and kind.value == wanted:
            found = True
            break
    return (
        check(
            found,
            f"annotation-action-{action_kind.lower()}",
            f"found annotation action /{action_kind}",
            f"no annotation action /{action_kind} was found",
        ),
    )


def check_page_additional_action(
    loaded: LoadedPdf,
    event: str,
    action_kind: str | None = None,
) -> tuple[ModuleCheck, ...]:
    found = False
    for page in all_page_dicts(loaded):
        additional = page.get("AA")
        if not isinstance(additional, PdfDictionary):
            continue
        candidate = additional.get(event)
        action_value = dereference(loaded, candidate)
        if not isinstance(action_value, PdfDictionary):
            continue
        if action_kind is None:
            found = True
            break
        kind = action_value.get("S")
        if isinstance(kind, PdfName) and kind.value == action_kind.encode("ascii"):
            found = True
            break
    return (
        check(
            found,
            f"page-additional-action-{event.lower()}",
            f"page /AA contains /{event} action",
            f"page /AA does not contain /{event} action",
        ),
    )


def check_action_chain(loaded: LoadedPdf, action_kind: str) -> tuple[ModuleCheck, ...]:
    wanted = action_kind.encode("ascii")
    found = False
    for obj in loaded.objects.values():
        for candidate in _iter_payloads(obj.value):
            if not isinstance(candidate, PdfDictionary):
                continue
            kind = candidate.get("S")
            if not isinstance(kind, PdfName) or kind.value != wanted:
                continue
            following = candidate.get("Next")
            if following is not None and dereference(loaded, following) is not None:
                found = True
                break
        if found:
            break
    return (
        check(
            found,
            f"action-chain-{action_kind.lower()}",
            f"found /{action_kind} action with /Next",
            f"no /{action_kind} action with /Next was found",
        ),
    )


def check_open_action(loaded: LoadedPdf, action_kind: str) -> tuple[ModuleCheck, ...]:
    root = catalog(loaded)
    value = root.get("OpenAction") if root is not None else None
    resolved = dereference(loaded, value)
    kind = resolved.get("S") if isinstance(resolved, PdfDictionary) else None
    actual = kind.value.decode("ascii", errors="replace") if isinstance(kind, PdfName) else None
    return (
        check(
            actual == action_kind,
            f"open-action-{action_kind.lower()}",
            f"catalog /OpenAction is /{action_kind}",
            f"catalog /OpenAction is {actual!r}, expected /{action_kind}",
        ),
    )


def check_javascript_marker(loaded: LoadedPdf, marker: str) -> tuple[ModuleCheck, ...]:
    wanted = marker.encode("utf-8")
    payloads = javascript_payloads(loaded)
    return (
        check(
            any(wanted in payload for payload in payloads),
            "javascript-marker",
            f"JavaScript payload contains {marker}",
            f"JavaScript payload does not contain {marker}",
        ),
    )


def check_form(
    loaded: LoadedPdf,
    *,
    field_name: str | None = None,
) -> tuple[ModuleCheck, ...]:
    form = acroform(loaded)
    fields = field_dicts(loaded)
    checks: list[ModuleCheck] = [
        check(
            form is not None,
            "acroform-present",
            "catalog contains /AcroForm",
            "catalog does not contain /AcroForm",
        )
    ]
    if field_name is None:
        checks.append(
            check(
                bool(fields),
                "form-fields",
                "AcroForm contains at least one field",
                "AcroForm contains no fields",
            )
        )
        return tuple(checks)
    wanted = field_name.encode("utf-8")
    names = []
    for field in fields:
        name = field.get("T")
        if isinstance(name, PdfString):
            names.append(name.data)
    checks.append(
        check(
            wanted in names,
            "form-field-name",
            f"found form field {field_name}",
            f"form field {field_name} is missing",
        )
    )
    return tuple(checks)


def check_xfa(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    form = acroform(loaded)
    xfa = form.get("XFA") if form is not None else None
    resolved = dereference(loaded, xfa)
    present = isinstance(resolved, (PdfStream, PdfArray))
    return (
        check(
            present,
            "xfa-present",
            "AcroForm contains an XFA payload",
            "AcroForm does not contain an XFA payload",
        ),
    )


def check_embedded_file(loaded: LoadedPdf, name: str) -> tuple[ModuleCheck, ...]:
    names = name_tree(loaded, "EmbeddedFiles")
    matching = [value for candidate, value in names if candidate == name]
    filespec = dereference(loaded, matching[0]) if matching else None
    stream_ok = False
    if isinstance(filespec, PdfDictionary):
        ef = dereference(loaded, filespec.get("EF"))
        if isinstance(ef, PdfDictionary):
            stream_ok = isinstance(dereference(loaded, ef.get("F")), PdfStream)
    return (
        check(
            bool(matching),
            "embedded-filespec",
            f"EmbeddedFiles contains {name}",
            f"EmbeddedFiles does not contain {name}",
        ),
        check(
            stream_ok,
            "embedded-file-stream",
            "embedded file specification resolves to a stream",
            "embedded file specification does not resolve to a stream",
        ),
    )


def check_associated_file(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    root = catalog(loaded)
    associated = root.get("AF") if root is not None else None
    present = isinstance(associated, PdfArray) and bool(associated.items)
    return (
        check(
            present,
            "associated-files",
            "catalog contains /AF associated files",
            "catalog does not contain /AF associated files",
        ),
    )


def check_name_tree(loaded: LoadedPdf, key: str) -> tuple[ModuleCheck, ...]:
    names = name_tree(loaded, key)
    return (
        check(
            bool(names),
            f"name-tree-{key.lower()}",
            f"/Names/{key} contains entries",
            f"/Names/{key} is missing or empty",
        ),
    )


def check_metadata(loaded: LoadedPdf, marker: str) -> tuple[ModuleCheck, ...]:
    stream = metadata_stream(loaded)
    wanted = marker.encode("utf-8")
    return (
        check(
            stream is not None,
            "metadata-stream",
            "catalog contains an XMP metadata stream",
            "catalog does not contain an XMP metadata stream",
        ),
        check(
            stream is not None and wanted in stream.data,
            "metadata-marker",
            f"XMP metadata contains {marker}",
            f"XMP metadata does not contain {marker}",
        ),
    )


def check_metadata_xml_valid(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    stream = metadata_stream(loaded)
    if stream is None:
        return (
            ModuleCheck(
                code="metadata-xml-valid",
                message="catalog does not contain an XMP metadata stream",
                passed=False,
            ),
        )
    try:
        ET.fromstring(stream.data)
    except ET.ParseError as exc:
        return (
            ModuleCheck(
                code="metadata-xml-valid",
                message=f"XMP metadata is not well-formed XML: {exc}",
                passed=False,
            ),
        )
    return (
        ModuleCheck(
            code="metadata-xml-valid",
            message="XMP metadata is well-formed XML",
            passed=True,
        ),
    )


def check_metadata_xml_invalid(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    stream = metadata_stream(loaded)
    if stream is None:
        return (
            ModuleCheck(
                code="metadata-xml-invalid",
                message="catalog does not contain an XMP metadata stream",
                passed=False,
            ),
        )
    try:
        ET.fromstring(stream.data)
    except ET.ParseError:
        parsed = False
    else:
        parsed = True
    return (
        check(
            not parsed,
            "metadata-xml-invalid",
            "XMP metadata is intentionally malformed XML",
            "XMP metadata unexpectedly parses as well-formed XML",
        ),
    )


def check_malformed_annotation(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    malformed = [
        annotation
        for annotation in all_annotation_dicts(loaded)
        if not isinstance(annotation.get("Rect"), PdfArray)
    ]
    return (
        check(
            bool(malformed),
            "annotation-malformed-rect",
            "found annotation with a non-array /Rect",
            "no annotation with a malformed /Rect was found",
        ),
    )


def check_malformed_form(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    fields = field_dicts(loaded)
    malformed = [
        field
        for field in fields
        if not isinstance(field.get("T"), PdfString) or not isinstance(field.get("FT"), PdfName)
    ]
    return (
        check(
            bool(fields) and bool(malformed),
            "form-malformed-field",
            "found form field without a valid /T or /FT entry",
            "no malformed form field was found",
        ),
    )


def check_malformed_embedded(loaded: LoadedPdf) -> tuple[ModuleCheck, ...]:
    names = name_tree(loaded, "EmbeddedFiles")
    malformed = False
    for _, value in names:
        filespec = dereference(loaded, value)
        if not isinstance(filespec, PdfDictionary):
            continue
        ef = dereference(loaded, filespec.get("EF"))
        if not isinstance(ef, PdfDictionary):
            malformed = True
            break
        if not isinstance(dereference(loaded, ef.get("F")), PdfStream):
            malformed = True
            break
    return (
        check(
            malformed,
            "embedded-malformed-filespec",
            "found intentionally malformed embedded file specification",
            "no malformed embedded file specification was found",
        ),
    )
