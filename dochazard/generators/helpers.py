from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from dochazard.core.objects import (
    PdfArray,
    PdfBool,
    PdfDictionary,
    PdfName,
    PdfNumber,
    PdfReference,
    PdfStream,
    PdfString,
)

__all__ = [
    "annotation_action",
    "appearance_stream",
    "file_attachment_annotation",
    "free_text_annotation",
    "goto_action",
    "gotor_action",
    "import_data_action",
    "javascript_action",
    "launch_action",
    "link_annotation",
    "named_action",
    "set_next_action",
    "submit_form_action",
    "text_annotation",
    "uri_action",
    "utf16be_hex_string",
    "widget_annotation",
]


def action(kind: str, entries: Mapping[str | bytes, Any] | None = None) -> PdfDictionary:
    result = PdfDictionary({b"S": PdfName(kind.encode("ascii"))})
    for key, value in (entries or {}).items():
        result[key] = value
    return result


def set_next_action(current: PdfDictionary, next_action: PdfDictionary) -> PdfDictionary:
    current[b"Next"] = next_action
    return current


def uri_action(uri: str) -> PdfDictionary:
    return action("URI", {b"URI": PdfString.from_text(uri)})


def launch_action(target: str) -> PdfDictionary:
    return action("Launch", {b"F": PdfString.from_text(target), b"NewWindow": PdfBool(True)})


def goto_action(page_ref: PdfReference, *, fit: str = "Fit") -> PdfDictionary:
    return action("GoTo", {b"D": PdfArray([page_ref, PdfName(fit.encode("ascii"))])})


def gotor_action(
    file_spec: PdfDictionary,
    *,
    page: int = 0,
    fit: str = "Fit",
) -> PdfDictionary:
    return action(
        "GoToR",
        {
            b"F": file_spec,
            b"D": PdfArray([PdfNumber(page), PdfName(fit.encode("ascii"))]),
            b"NewWindow": PdfBool(True),
        },
    )


def named_action(name: str) -> PdfDictionary:
    return action("Named", {b"N": PdfName(name.encode("ascii"))})


def submit_form_action(url: str, *, flags: int = 4) -> PdfDictionary:
    return action(
        "SubmitForm",
        {
            b"F": PdfDictionary(
                {
                    b"FS": PdfName(b"URL"),
                    b"F": PdfString.from_text(url),
                }
            ),
            b"Flags": PdfNumber(flags),
        },
    )


def import_data_action(path: str) -> PdfDictionary:
    return action("ImportData", {b"F": PdfString.from_text(path)})


def javascript_action(script: str | bytes) -> PdfDictionary:
    payload = script.encode("utf-8") if isinstance(script, str) else script
    return action("JavaScript", {b"JS": PdfString(payload)})


def annotation_action(action_dictionary: PdfDictionary) -> PdfDictionary:
    return action_dictionary


def _rect(rect: tuple[float, float, float, float]) -> PdfArray:
    return PdfArray([PdfNumber(value) for value in rect])


def link_annotation(
    rect: tuple[float, float, float, float],
    *,
    action_dictionary: PdfDictionary | None = None,
    contents: str | None = None,
    border: tuple[float, float, float] = (0, 0, 1),
) -> PdfDictionary:
    annotation = PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"Link"),
            b"Rect": _rect(rect),
            b"F": PdfNumber(4),
            b"Border": PdfArray([PdfNumber(value) for value in border]),
        }
    )
    if action_dictionary is not None:
        annotation[b"A"] = action_dictionary
    if contents is not None:
        annotation[b"Contents"] = PdfString.from_text(contents)
    return annotation


def text_annotation(
    rect: tuple[float, float, float, float],
    contents: str,
    *,
    name: str = "Comment",
    open_note: bool = False,
) -> PdfDictionary:
    return PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"Text"),
            b"Rect": _rect(rect),
            b"Contents": PdfString.from_text(contents),
            b"Name": PdfName(name.encode("ascii")),
            b"Open": PdfBool(open_note),
            b"F": PdfNumber(4),
        }
    )


def free_text_annotation(
    rect: tuple[float, float, float, float],
    contents: str,
    *,
    appearance: PdfReference | None = None,
) -> PdfDictionary:
    annotation = PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"FreeText"),
            b"Rect": _rect(rect),
            b"Contents": PdfString.from_text(contents),
            b"DA": PdfString.from_text("/Helv 10 Tf 0 g"),
            b"F": PdfNumber(4),
        }
    )
    if appearance is not None:
        annotation[b"AP"] = PdfDictionary({b"N": appearance})
    return annotation


def file_attachment_annotation(
    rect: tuple[float, float, float, float],
    filespec: PdfReference,
    *,
    contents: str,
    name: str = "PushPin",
) -> PdfDictionary:
    return PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"FileAttachment"),
            b"Rect": _rect(rect),
            b"FS": filespec,
            b"Contents": PdfString.from_text(contents),
            b"Name": PdfName(name.encode("ascii")),
            b"F": PdfNumber(4),
        }
    )


def widget_annotation(
    rect: tuple[float, float, float, float],
    *,
    field_name: str,
    value: str = "",
    field_type: str = "Tx",
) -> PdfDictionary:
    return PdfDictionary(
        {
            b"Type": PdfName(b"Annot"),
            b"Subtype": PdfName(b"Widget"),
            b"FT": PdfName(field_type.encode("ascii")),
            b"T": PdfString.from_text(field_name),
            b"V": PdfString.from_text(value),
            b"Rect": _rect(rect),
            b"F": PdfNumber(4),
            b"Ff": PdfNumber(0),
        }
    )


def appearance_stream(
    content: bytes,
    *,
    bbox: tuple[float, float, float, float] = (0, 0, 200, 40),
) -> PdfStream:
    return PdfStream(
        PdfDictionary(
            {
                b"Type": PdfName(b"XObject"),
                b"Subtype": PdfName(b"Form"),
                b"BBox": _rect(bbox),
                b"Resources": PdfDictionary(),
            }
        ),
        content,
    )


def utf16be_hex_string(value: str) -> PdfString:
    return PdfString.hex(b"\xfe\xff" + value.encode("utf-16-be"))
