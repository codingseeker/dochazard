from __future__ import annotations

import gzip
import io
import struct
import tarfile
import zipfile
import zlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from dochazard.generators.base import DocumentSpec, generate_minimal_pdf

__all__ = [
    "GENERATORS",
    "GenerationContext",
    "generate",
    "zip_document",
]


@dataclass(frozen=True, slots=True)
class GenerationContext:
    seed: int = 0
    title: str = "DocHazard sample"
    text: str = ""
    external_target: str | None = "https://example.invalid/dochazard"

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("seed must be a non-negative integer")
        for name in ("title", "text"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"{name} must be a string")
        if self.external_target is not None and not isinstance(self.external_target, str):
            raise TypeError("external_target must be a string or None")

    @property
    def body(self) -> str:
        return self.text or f"DocHazard deterministic sample for seed {self.seed}"


Generator = Callable[[GenerationContext], bytes]


def zip_document(members: Mapping[str, bytes | str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


def _chunk(chunk_type: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", checksum)


def _png(context: GenerationContext) -> bytes:
    width = 3 + context.seed % 5
    height = 2 + context.seed % 4
    pixel = bytes(((context.seed * 31) % 256, (context.seed * 17) % 256, 0x40))
    raw = b"".join(b"\x00" + pixel * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    text = f"seed\x00{context.seed}".encode("latin-1")
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"tEXt", text)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def _jpeg(context: GenerationContext) -> bytes:
    width = 4 + context.seed % 4
    height = 3 + context.seed % 3
    comment = f"DocHazard seed {context.seed}".encode("ascii")
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    com = b"\xff\xfe" + struct.pack(">H", len(comment) + 2) + comment
    sof = (
        b"\xff\xc0"
        + struct.pack(">H", 11)
        + b"\x08"
        + struct.pack(">HH", height, width)
        + b"\x01\x01\x11\x00"
    )
    sos = b"\xff\xda" + struct.pack(">H", 8) + b"\x01\x01\x00\x00\x3f\x00"
    return b"\xff\xd8" + app0 + com + sof + sos + b"\x00\x01\x02" + b"\xff\xd9"


def _gif(context: GenerationContext) -> bytes:
    width = 2 + context.seed % 5
    height = 2 + context.seed % 4
    lsd = struct.pack("<HHBBB", width, height, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff"
    comment = f"DocHazard seed {context.seed}".encode("latin-1")
    comment_block = b"\x21\xfe" + bytes([len(comment)]) + comment + b"\x00"
    image = b"\x2c" + struct.pack("<HHHHB", 0, 0, width, height, 0) + b"\x02\x02\x44\x01\x00"
    return b"GIF89a" + lsd + comment_block + image + b"\x3b"


def _webp(context: GenerationContext) -> bytes:
    width = 2 + context.seed % 5
    height = 2 + context.seed % 4
    bits = (width - 1) | ((height - 1) << 14)
    body = b"\x2f" + struct.pack("<I", bits) + b"\x00" * 8
    chunk = b"VP8L" + struct.pack("<I", len(body)) + body
    riff = b"WEBP" + chunk + (b"\x00" if len(chunk) % 2 else b"")
    return b"RIFF" + struct.pack("<I", len(riff)) + riff


def _tiff(context: GenerationContext) -> bytes:
    width = 3 + context.seed % 5
    height = 2 + context.seed % 4
    make = f"DocHazard-seed-{context.seed}".encode("ascii") + b"\x00"
    entries = [
        (256, 4, 1, struct.pack("<I", width)),
        (257, 4, 1, struct.pack("<I", height)),
        (259, 3, 1, struct.pack("<H", 1) + b"\x00\x00"),
        (262, 3, 1, struct.pack("<H", 2) + b"\x00\x00"),
        (271, 2, len(make), b""),
    ]
    ifd = struct.pack("<H", len(entries))
    base_offset = 8 + 2 + len(entries) * 12 + 4
    for tag, type_id, count, value in entries:
        if tag == 271:
            ifd += struct.pack("<HHI", tag, type_id, count) + struct.pack("<I", base_offset)
        else:
            ifd += struct.pack("<HHI", tag, type_id, count) + value
    ifd += struct.pack("<I", 0)
    return b"II*\x00" + struct.pack("<I", 8) + ifd + make


def _bmp(context: GenerationContext) -> bytes:
    width = 3 + context.seed % 5
    height = 2 + context.seed % 4
    row = (width * 24 + 31) // 32 * 4
    pixels = bytes(((context.seed * 13) % 256, 0x20, 0x40)) * (row * height // 3 + 1)
    pixels = pixels[: row * height]
    offset = 54
    size = offset + len(pixels)
    header = b"BM" + struct.pack("<IHHI", size, 0, 0, offset)
    dib = struct.pack(
        "<IiiHHIIiiII",
        40,
        width,
        height,
        1,
        24,
        0,
        len(pixels),
        2835,
        2835,
        0,
        0,
    )
    return header + dib + pixels


def _txt(context: GenerationContext) -> bytes:
    return f"{context.title}\n{context.body}\n".encode()


def _markdown(context: GenerationContext) -> bytes:
    target = context.external_target or "https://example.invalid/dochazard"
    return (
        f"# {context.title}\n\n"
        f"{context.body}\n\n"
        f"- seed: {context.seed}\n"
        f"- reference: [DocHazard]({target})\n"
    ).encode()


def _html(context: GenerationContext) -> bytes:
    target = context.external_target or "https://example.invalid/dochazard"
    return (
        "<!doctype html><html><head>"
        f"<title>{context.title}</title></head><body>"
        f"<h1>{context.title}</h1><p>{context.body}</p>"
        f"<a href='{target}'>reference</a>"
        "</body></html>"
    ).encode()


def _xml(context: GenerationContext) -> bytes:
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        f"<document seed='{context.seed}'><title>{context.title}</title>"
        f"<text>{context.body}</text></document>"
    ).encode()


def _svg(context: GenerationContext) -> bytes:
    width = 16 + context.seed % 8
    height = 12 + context.seed % 6
    return (
        "<svg xmlns='http://www.w3.org/2000/svg' "
        f"width='{width}' height='{height}' viewBox='0 0 {width} {height}'>"
        f"<title>{context.title}</title>"
        f"<rect width='{width}' height='{height}' fill='#334455'/>"
        "</svg>"
    ).encode()


def _rtf(context: GenerationContext) -> bytes:
    text = context.body.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    return f"{{\\rtf1\\ansi {context.title}\\par {text}\\par seed {context.seed}}}".encode(
        "ascii", "replace"
    )


def _docx(context: GenerationContext) -> bytes:
    document = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
        f"<w:body><w:p><w:r><w:t>{context.body}</w:t></w:r></w:p></w:body></w:document>"
    )
    content_types = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        "<Default Extension='rels' "
        "ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
        "<Default Extension='xml' ContentType='application/xml'/></Types>"
    )
    rels = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        "<Relationship Id='rId1' "
        "Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' "
        "Target='word/document.xml'/></Relationships>"
    )
    return zip_document(
        {
            "[Content_Types].xml": content_types,
            "_rels/.rels": rels,
            "word/document.xml": document,
        }
    )


def _pptx(context: GenerationContext) -> bytes:
    presentation = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<p:presentation xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<p:sldIdLst><p:sldId id='256' r:id='rId1'/></p:sldIdLst></p:presentation>"
    )
    slide = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<p:sld xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'>"
        f"<p:cSld><p:spTree><p:sp><p:txBody><a:p xmlns:a='urn:a'>"
        f"<a:r><a:t>{context.body}</a:t></a:r></a:p></p:txBody></p:sp>"
        "</p:spTree></p:cSld></p:sld>"
    )
    return zip_document(
        {
            "[Content_Types].xml": "<Types/>",
            "ppt/presentation.xml": presentation,
            "ppt/slides/slide1.xml": slide,
        }
    )


def _xlsx(context: GenerationContext) -> bytes:
    workbook = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<workbook xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<sheets><sheet name='Sheet1' sheetId='1' r:id='rId1'/></sheets>"
        f"<definedNames><definedName name='Seed'>{context.seed}</definedName></definedNames>"
        "</workbook>"
    )
    sheet = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<worksheet xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'>"
        "<sheetData><row r='1'><c r='A1'><v>1</v></c><c r='A2'><v>2</v></c>"
        "<c r='A3'><f>SUM(A1:A2)</f></c></row></sheetData></worksheet>"
    )
    return zip_document(
        {
            "[Content_Types].xml": "<Types/>",
            "xl/workbook.xml": workbook,
            "xl/worksheets/sheet1.xml": sheet,
        }
    )


def _odf(kind: str, context: GenerationContext) -> bytes:
    media_types = {
        "odt": "application/vnd.oasis.opendocument.text",
        "ods": "application/vnd.oasis.opendocument.spreadsheet",
        "odp": "application/vnd.oasis.opendocument.presentation",
    }
    content = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<office:document-content "
        "xmlns:office='urn:oasis:names:tc:opendocument:xmlns:office:1.0' "
        "xmlns:text='urn:oasis:names:tc:opendocument:xmlns:text:1.0' "
        "xmlns:table='urn:oasis:names:tc:opendocument:xmlns:table:1.0'>"
        f"<office:body><text:p>{context.body}</text:p><table:table/></office:body>"
        "</office:document-content>"
    )
    meta = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<office:document-meta "
        "xmlns:office='urn:oasis:names:tc:opendocument:xmlns:office:1.0' "
        "xmlns:dc='http://purl.org/dc/elements/1.1/'>"
        f"<office:meta><dc:title>{context.title}</dc:title></office:meta>"
        "</office:document-meta>"
    )
    manifest = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<manifest:manifest "
        "xmlns:manifest='urn:oasis:names:tc:opendocument:xmlns:manifest:1.0'>"
        f"<manifest:file-entry manifest:full-path='/' "
        f"manifest:media-type='{media_types[kind]}'/></manifest:manifest>"
    )
    return zip_document(
        {
            "mimetype": media_types[kind],
            "content.xml": content,
            "meta.xml": meta,
            "META-INF/manifest.xml": manifest,
        }
    )


def _epub(context: GenerationContext) -> bytes:
    container = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<container xmlns='urn:oasis:names:tc:opendocument:xmlns:container'>"
        "<rootfiles><rootfile full-path='OEBPS/content.opf' "
        "media-type='application/oebps-package+xml'/></rootfiles></container>"
    )
    opf = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<package xmlns='http://www.idpf.org/2007/opf' version='3.0' unique-identifier='id'>"
        "<metadata xmlns:dc='http://purl.org/dc/elements/1.1/'>"
        f"<dc:title>{context.title}</dc:title><dc:language>en</dc:language>"
        f"<dc:identifier id='id'>urn:uuid:dochazard-{context.seed}</dc:identifier>"
        "</metadata><manifest><item id='c1' href='chapter1.xhtml' "
        "media-type='application/xhtml+xml'/></manifest>"
        "<spine><itemref idref='c1'/></spine></package>"
    )
    chapter = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<html xmlns='http://www.w3.org/1999/xhtml'><body>"
        f"<h1>{context.title}</h1><p>{context.body}</p></body></html>"
    )
    return zip_document(
        {
            "mimetype": "application/epub+zip",
            "META-INF/container.xml": container,
            "OEBPS/content.opf": opf,
            "OEBPS/chapter1.xhtml": chapter,
        }
    )


def _gzip(context: GenerationContext) -> bytes:
    return gzip.compress(f"{context.title}\n{context.body}\n".encode(), mtime=0)


def _tar(context: GenerationContext) -> bytes:
    payload = f"{context.title}\n{context.body}\n".encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        info = tarfile.TarInfo("document.txt")
        info.size = len(payload)
        info.mode = 0o644
        info.mtime = 0
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


GENERATORS: dict[str, Generator] = {
    "baseline-pdf": lambda context: generate_minimal_pdf(
        DocumentSpec(seed=context.seed, title=context.title, text=context.body)
    ),
    "baseline-png": _png,
    "baseline-jpeg": _jpeg,
    "baseline-gif": _gif,
    "baseline-webp": _webp,
    "baseline-tiff": _tiff,
    "baseline-bmp": _bmp,
    "baseline-txt": _txt,
    "baseline-markdown": _markdown,
    "baseline-html": _html,
    "baseline-xml": _xml,
    "baseline-svg": _svg,
    "baseline-rtf": _rtf,
    "baseline-docx": _docx,
    "baseline-pptx": _pptx,
    "baseline-xlsx": _xlsx,
    "baseline-odt": lambda context: _odf("odt", context),
    "baseline-ods": lambda context: _odf("ods", context),
    "baseline-odp": lambda context: _odf("odp", context),
    "baseline-epub": _epub,
    "baseline-gzip": _gzip,
    "baseline-tar": _tar,
}


def generate(generator_id: str, context: GenerationContext | None = None) -> bytes:
    generator = GENERATORS.get(generator_id)
    if generator is None:
        raise KeyError(f"unknown artifact generator: {generator_id}")
    return generator(context or GenerationContext())
