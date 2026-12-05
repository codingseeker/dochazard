from __future__ import annotations

import io
import tarfile
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass

__all__ = [
    "MUTATIONS",
    "Mutation",
    "MutationError",
    "mutate",
    "mutation_ids",
    "mutations_for",
]


class MutationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Mutation:
    mutation_id: str
    description: str
    formats: tuple[str, ...]
    apply: Callable[[bytes, int], bytes]
    expected_findings: tuple[str, ...] = ()
    expects_valid: bool | None = None

    def __post_init__(self) -> None:
        if not self.mutation_id:
            raise ValueError("mutations need an id")
        if not self.formats:
            raise ValueError("mutations need at least one format")
        if not callable(self.apply):
            raise TypeError("mutation apply must be callable")

    def supports(self, format_id: str) -> bool:
        return "*" in self.formats or format_id in self.formats

    def to_dict(self) -> dict[str, object]:
        return {
            "mutation_id": self.mutation_id,
            "description": self.description,
            "formats": list(self.formats),
            "expected_findings": list(self.expected_findings),
            "expects_valid": self.expects_valid,
        }


def _truncate(data: bytes, seed: int) -> bytes:
    if len(data) < 8:
        return data
    cut = max(1, min(len(data) // 4, 32 + seed))
    return data[:-cut]


def _flip_byte(data: bytes, seed: int) -> bytes:
    if len(data) < 4:
        return data
    position = len(data) // 2 + (seed % max(1, len(data) // 4))
    position = min(position, len(data) - 1)
    payload = bytearray(data)
    payload[position] ^= 0xFF
    return bytes(payload)


def _append_trailing(data: bytes, seed: int) -> bytes:
    return data + b"DOC-HAZARD-TRAILING-" + str(seed).encode("ascii")


def _html_script(data: bytes, seed: int) -> bytes:
    snippet = b"<script>alert(" + str(seed).encode("ascii") + b")</script>"
    marker = b"</body>"
    if marker in data:
        return data.replace(marker, snippet + marker, 1)
    return data + snippet


def _svg_script(data: bytes, seed: int) -> bytes:
    snippet = b"<script>alert(" + str(seed).encode("ascii") + b")</script>"
    marker = b"</svg>"
    if marker in data:
        return data.replace(marker, snippet + marker, 1)
    return data + snippet


def _xml_entity(data: bytes, seed: int) -> bytes:
    declaration = b"<!DOCTYPE document [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]>\n"
    marker = b"?>"
    if marker in data:
        return data.replace(marker, marker + declaration, 1)
    return declaration + data


def _markdown_script(data: bytes, seed: int) -> bytes:
    return data + b"\n[active](javascript:alert(" + str(seed).encode("ascii") + b"))\n"


def _rewrite_zip(
    data: bytes,
    extra: tuple[tuple[str, bytes], ...],
    *,
    duplicate: str | None = None,
) -> bytes:
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data), "r") as source,
        zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            if info.is_dir():
                target.writestr(info.filename, b"")
                continue
            target.writestr(info.filename, source.read(info.filename))
        for name, payload in extra:
            target.writestr(name, payload)
        if duplicate is not None:
            target.writestr(duplicate, b"duplicate")
            target.writestr(duplicate, b"duplicate")
    return buffer.getvalue()


def _zip_slip(data: bytes, seed: int) -> bytes:
    return _rewrite_zip(data, (("../evil-" + str(seed) + ".txt", b"escape"),))


def _zip_duplicate(data: bytes, seed: int) -> bytes:
    return _rewrite_zip(data, (), duplicate="duplicate-" + str(seed) + ".txt")


def _zip_macro(data: bytes, seed: int) -> bytes:
    extras = (
        ("word/vbaProject.bin", b"macro"),
        ("xl/vbaProject.bin", b"macro"),
        ("ppt/vbaProject.bin", b"macro"),
        ("Basic/Standard/Module1.xba", b"macro"),
    )
    return _rewrite_zip(data, extras)


def _gzip_crc(data: bytes, seed: int) -> bytes:
    if len(data) < 8:
        return data
    payload = bytearray(data)
    payload[-8] ^= 0xFF
    return bytes(payload)


def _tar_traversal(data: bytes, seed: int) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        info = tarfile.TarInfo("../evil-" + str(seed) + ".txt")
        payload = b"escape"
        info.size = len(payload)
        info.mode = 0o644
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def _rtf_active(data: bytes, seed: int) -> bytes:
    snippet = b'{\\object\\objemb{\\*\\objclass Word.Document}}{\\field{\\*\\fldinst HYPERLINK "https://example.invalid/"}}'
    marker = b"{\\rtf1"
    if data.startswith(marker):
        return marker + b"\\ansi" + snippet + data[len(marker) :]
    return b"{\\rtf1\\ansi" + snippet + b"}"


def _png_pdf_polyglot(data: bytes, seed: int) -> bytes:
    return data + b"\n%PDF-1.7\n%%EOF\n"


def _gzip_trailing(data: bytes, seed: int) -> bytes:
    return data + b"TRAILING-" + str(seed).encode("ascii")


def _tar_add_file(data: bytes, seed: int) -> bytes:
    buffer = io.BytesIO(data)
    with tarfile.open(fileobj=buffer, mode="a", format=tarfile.USTAR_FORMAT) as archive:
        payload = b"added-" + str(seed).encode("ascii")
        info = tarfile.TarInfo("added.txt")
        info.size = len(payload)
        info.mode = 0o644
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def _zip_add_text(data: bytes, seed: int) -> bytes:
    return _rewrite_zip(data, (("added-" + str(seed) + ".txt", b"added"),))


def _crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


MUTATIONS: tuple[Mutation, ...] = (
    Mutation(
        "truncate",
        "remove bytes from the end of the document",
        ("*",),
        _truncate,
        ("truncated", "missing", "short"),
        False,
    ),
    Mutation(
        "flip-byte",
        "flip a deterministic byte in the document body",
        ("*",),
        _flip_byte,
        (),
        None,
    ),
    Mutation(
        "append-trailing",
        "append inert trailing data after the document",
        ("*",),
        _append_trailing,
        ("trailing",),
        None,
    ),
    Mutation(
        "html-script",
        "insert an inline script element into HTML",
        ("html",),
        _html_script,
        ("html-script",),
        True,
    ),
    Mutation(
        "svg-script",
        "insert an inline script element into SVG",
        ("svg",),
        _svg_script,
        ("svg-script",),
        True,
    ),
    Mutation(
        "xml-entity",
        "add an external entity declaration to XML",
        ("xml",),
        _xml_entity,
        ("xml-doctype", "xml-external-entity"),
        True,
    ),
    Mutation(
        "markdown-script",
        "append an active Markdown link",
        ("markdown",),
        _markdown_script,
        ("markdown-active-url",),
        True,
    ),
    Mutation(
        "zip-slip",
        "add a traversal path to a ZIP container",
        ("docx", "pptx", "xlsx", "odt", "ods", "odp", "epub"),
        _zip_slip,
        ("zip-unsafe-path",),
        True,
    ),
    Mutation(
        "zip-duplicate",
        "add duplicate member names to a ZIP container",
        ("docx", "pptx", "xlsx", "odt", "ods", "odp", "epub"),
        _zip_duplicate,
        ("zip-duplicate-name",),
        True,
    ),
    Mutation(
        "zip-macro",
        "add macro-like parts to an office container",
        ("docx", "pptx", "xlsx", "odt", "ods", "odp"),
        _zip_macro,
        ("macro",),
        True,
    ),
    Mutation(
        "gzip-corrupt-crc",
        "corrupt the GZIP payload CRC",
        ("gzip",),
        _gzip_crc,
        ("gzip-crc",),
        False,
    ),
    Mutation(
        "gzip-trailing",
        "append trailing bytes after a GZIP member",
        ("gzip",),
        _gzip_trailing,
        ("gzip-trailing-data",),
        True,
    ),
    Mutation(
        "tar-traversal",
        "replace a TAR archive with a traversal entry",
        ("tar",),
        _tar_traversal,
        ("tar-path-traversal",),
        True,
    ),
    Mutation(
        "tar-add-file",
        "append a regular member to a TAR archive",
        ("tar",),
        _tar_add_file,
        (),
        True,
    ),
    Mutation(
        "rtf-active",
        "insert an embedded object and an active field into RTF",
        ("rtf",),
        _rtf_active,
        ("rtf-embedded-object", "rtf-active-field"),
        True,
    ),
    Mutation(
        "png-pdf-polyglot",
        "append a PDF header to a PNG image",
        ("png",),
        _png_pdf_polyglot,
        ("polyglot",),
        None,
    ),
    Mutation(
        "zip-add-entry",
        "add a regular text member to a ZIP container",
        ("docx", "pptx", "xlsx", "odt", "ods", "odp", "epub"),
        _zip_add_text,
        (),
        True,
    ),
)

_BY_ID = {mutation.mutation_id: mutation for mutation in MUTATIONS}


def mutation_ids() -> tuple[str, ...]:
    return tuple(sorted(_BY_ID))


def mutations_for(format_id: str) -> tuple[Mutation, ...]:
    return tuple(mutation for mutation in MUTATIONS if mutation.supports(format_id))


def mutate(
    data: bytes,
    mutation_id: str,
    *,
    format_id: str | None = None,
    seed: int = 0,
) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    mutation = _BY_ID.get(mutation_id)
    if mutation is None:
        raise MutationError(f"unknown mutation: {mutation_id}")
    if format_id is not None and not mutation.supports(format_id):
        raise MutationError(f"mutation {mutation_id} does not support format {format_id}")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    return mutation.apply(bytes(data), seed)


def crc32_value(data: bytes) -> int:
    return _crc32(data)
