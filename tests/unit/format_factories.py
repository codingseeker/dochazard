from __future__ import annotations

import gzip
import io
import struct
import tarfile
import zipfile
import zlib
from collections.abc import Mapping, Sequence


def zip_bytes(members: Mapping[str, bytes | str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members.items():
            archive.writestr(name, payload)
    return buffer.getvalue()


def png_chunk(chunk_type: bytes, payload: bytes, crc: int | None = None) -> bytes:
    checksum = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF if crc is None else crc
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", checksum)


def make_png(
    *,
    width: int = 2,
    height: int = 2,
    corrupt_crc: bool = False,
    text: bool = False,
    truncated: bool = False,
    trailing: bytes = b"",
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    idat = zlib.compress(raw)
    crc = 0xDEADBEEF if corrupt_crc else None
    chunks = [
        png_chunk(b"IHDR", ihdr),
        png_chunk(b"IDAT", idat, crc),
        png_chunk(b"IEND", b""),
    ]
    if text:
        chunks.insert(2, png_chunk(b"tEXt", b"Author\x00DocHazard"))
    payload = b"\x89PNG\r\n\x1a\n" + b"".join(chunks)
    if truncated:
        payload = payload[:-8]
    return payload + trailing


def make_jpeg(
    *,
    width: int = 4,
    height: int = 3,
    jfif: bool = True,
    comment: bool = False,
    exif: bool = False,
    truncated: bool = False,
    trailing: bytes = b"",
) -> bytes:
    app0 = b""
    if jfif:
        app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x02\x00\x00\x01\x00\x01\x00\x00"
    app1 = b""
    if exif:
        body = b"Exif\x00\x00" + b"II*\x00" + b"\x00" * 8
        app1 = b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body
    com = b""
    if comment:
        body = b"DocHazard JPEG"
        com = b"\xff\xfe" + struct.pack(">H", len(body) + 2) + body
    sof = (
        b"\xff\xc0"
        + struct.pack(">H", 11)
        + b"\x08"
        + struct.pack(">HH", height, width)
        + b"\x01\x01\x11\x00"
    )
    sos = b"\xff\xda" + struct.pack(">H", 8) + b"\x01\x01\x00\x00\x3f\x00"
    scan = b"\x00\x01\x02\x03"
    payload = b"\xff\xd8" + app0 + app1 + com + sof + sos + scan + b"\xff\xd9"
    if truncated:
        payload = payload[:-2]
    return payload + trailing


def make_gif(
    *,
    width: int = 2,
    height: int = 2,
    comment: str | None = None,
    application: bool = False,
    truncated: bool = False,
    trailing: bytes = b"",
) -> bytes:
    header = b"GIF89a"
    lsd = struct.pack("<HHBBB", width, height, 0x80, 0, 0) + b"\x00\x00\x00\xff\xff\xff"
    blocks: list[bytes] = []
    if comment is not None:
        raw = comment.encode("latin-1")
        blocks.append(b"\x21\xfe" + bytes([len(raw)]) + raw + b"\x00")
    if application:
        identifier = b"NETSCAPE2.0"
        data = b"\x01\x00\x00"
        blocks.append(b"\x21\xff\x0b" + identifier + bytes([len(data)]) + data + b"\x00")
    image = b"\x2c" + struct.pack("<HHHHB", 0, 0, width, height, 0) + b"\x02\x02\x44\x01\x00"
    payload = header + lsd + b"".join(blocks) + image + b"\x3b"
    if truncated:
        payload = payload[:-4]
    return payload + trailing


def make_webp(
    *,
    width: int = 2,
    height: int = 2,
    lossless: bool = True,
    features: bool = False,
    truncated: bool = False,
    trailing: bytes = b"",
) -> bytes:
    chunks: list[bytes] = []
    if features:
        flags = 0x10
        body = bytes([flags]) + b"\x00" * 3 + (width - 1).to_bytes(3, "little")
        body += (height - 1).to_bytes(3, "little")
        chunks.append(b"VP8X" + struct.pack("<I", len(body)) + body)
    if lossless:
        bits = (width - 1) | ((height - 1) << 14)
        body = b"\x2f" + struct.pack("<I", bits)
        body += b"\x00" * 8
        chunks.append(b"VP8L" + struct.pack("<I", len(body)) + body)
    else:
        body = b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", width, height) + b"\x00" * 4
        chunks.append(b"VP8 " + struct.pack("<I", len(body)) + body)
    body = b"WEBP" + b"".join(chunk + (b"\x00" if len(chunk) % 2 else b"") for chunk in chunks)
    payload = b"RIFF" + struct.pack("<I", len(body)) + body
    if truncated:
        payload = payload[:-2]
    return payload + trailing


def make_tiff(
    *,
    width: int = 3,
    height: int = 2,
    make: str | None = None,
    big_endian: bool = False,
    bad_magic: bool = False,
) -> bytes:
    endian = ">" if big_endian else "<"
    header = b"MM\x00*" if big_endian else b"II*\x00"
    magic = 43 if bad_magic else 42
    header = header[:2] + struct.pack(f"{endian}H", magic)
    entries: list[tuple[int, int, int, bytes]] = [
        (256, 4, 1, struct.pack(f"{endian}I", width)),
        (257, 4, 1, struct.pack(f"{endian}I", height)),
        (259, 3, 1, struct.pack(f"{endian}H", 1) + b"\x00\x00"),
        (262, 3, 1, struct.pack(f"{endian}H", 2) + b"\x00\x00"),
    ]
    extra = b""
    if make is not None:
        raw = make.encode("ascii") + b"\x00"
        entries.append((271, 2, len(raw), b""))
        extra = raw
    ifd = struct.pack(f"{endian}H", len(entries))
    base_offset = 8 + 2 + len(entries) * 12 + 4
    for tag, type_id, count, value in entries:
        if tag == 271:
            ifd += struct.pack(f"{endian}HHI", tag, type_id, count)
            ifd += struct.pack(f"{endian}I", base_offset)
        else:
            ifd += struct.pack(f"{endian}HHI", tag, type_id, count) + value
    ifd += struct.pack(f"{endian}I", 0)
    return header + struct.pack(f"{endian}I", 8) + ifd + extra


def make_bmp(
    *,
    width: int = 2,
    height: int = 2,
    bits: int = 24,
    compression: int = 0,
    declared_size: int | None = None,
) -> bytes:
    row = (width * bits + 31) // 32 * 4
    pixels = b"\x00" * row * abs(height)
    offset = 54
    size = offset + len(pixels)
    header = b"BM" + struct.pack(
        "<IHHI", size if declared_size is None else declared_size, 0, 0, offset
    )
    dib = struct.pack(
        "<IiiHHIIiiII",
        40,
        width,
        height,
        1,
        bits,
        compression,
        len(pixels),
        2835,
        2835,
        0,
        0,
    )
    return header + dib + pixels


def make_tar(members: Sequence[tuple[str, bytes]], *, trailing_zero: bool = True) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, payload in members:
            info = tarfile.TarInfo(name)
            if name.endswith("/"):
                info.type = tarfile.DIRTYPE
                info.size = 0
            else:
                info.size = len(payload)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(payload))
    payload = buffer.getvalue()
    if not trailing_zero:
        payload = payload.rstrip(b"\x00")
    return payload


def _xml(document: str) -> bytes:
    return document.encode("utf-8")


def make_docx(
    *,
    macros: bool = False,
    embedded: bool = False,
    external_rel: bool = False,
    active_field: bool = False,
    alt_chunk: bool = False,
) -> bytes:
    paragraph = "<w:p><w:r><w:t>Hello</w:t></w:r></w:p>"
    if active_field:
        paragraph += (
            "<w:p><w:r><w:instrText>DDEAUTO c:\\\\windows\\\\system32</w:instrText></w:r></w:p>"
        )
    if alt_chunk:
        paragraph += '<w:altChunk r:id="rIdAlt"/>'
    document = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        f"<w:body>{paragraph}<w:tbl/></w:body></w:document>"
    )
    content_types = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
        "<Default Extension='xml' ContentType='application/xml'/>"
        + (
            "<Override PartName='/word/vbaProject.bin' "
            "ContentType='application/vnd.ms-office.vbaProject'/>"
            if macros
            else ""
        )
        + "</Types>"
    )
    root_rels = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' Target='word/document.xml'/>"
        "</Relationships>"
    )
    extra_rel = ""
    if external_rel:
        extra_rel = (
            "<Relationship Id='rId9' "
            "Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink' "
            "Target='https://example.invalid/doc' TargetMode='External'/>"
        )
    if alt_chunk:
        extra_rel += (
            "<Relationship Id='rIdAlt' "
            "Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/aFChunk' "
            "Target='alt.html'/>"
        )
    document_rels = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        f"{extra_rel}</Relationships>"
    )
    members: dict[str, bytes | str] = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "word/document.xml": document,
        "word/_rels/document.xml.rels": document_rels,
    }
    if macros:
        members["word/vbaProject.bin"] = b"\x00macro"
    if embedded:
        members["word/embeddings/oleObject1.bin"] = b"OLE"
        members["word/media/image1.png"] = make_png()
    return zip_bytes(members)


def make_pptx(*, macro: bool = False, embedded: bool = False, external: bool = False) -> bytes:
    presentation = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<p:presentation xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<p:sldIdLst><p:sldId id='256' r:id='rId1'/></p:sldIdLst></p:presentation>"
    )
    slide = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<p:sld xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'>"
        "<p:cSld><p:spTree><p:graphicFrame><a:graphic "
        "xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main'>"
        "<a:graphicData><p:oleObj/></a:graphicData></a:graphic></p:graphicFrame>"
        "</p:spTree></p:cSld></p:sld>"
    )
    rel_target = "https://example.invalid/media" if external else "../media/video1.mp4"
    slide_rels = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
        f"<Relationship Id='rId2' Type='media' Target='{rel_target}' "
        f"{'TargetMode="External"' if external else ''}/>"
        "</Relationships>"
    )
    content_types = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        + (
            "<Override PartName='/ppt/vbaProject.bin' "
            "ContentType='application/vnd.ms-office.vbaProject'/>"
            if macro
            else ""
        )
        + "</Types>"
    )
    members: dict[str, bytes | str] = {
        "[Content_Types].xml": content_types,
        "ppt/presentation.xml": presentation,
        "ppt/slides/slide1.xml": slide,
        "ppt/slides/_rels/slide1.xml.rels": slide_rels,
    }
    if macro:
        members["ppt/vbaProject.bin"] = b"\x00macro"
    if embedded:
        members["ppt/embeddings/Microsoft_Excel_Worksheet1.xlsx"] = b"PK\x03\x04"
        members["ppt/media/image1.png"] = make_png()
    return zip_bytes(members)


def make_xlsx(
    *,
    formulas: Sequence[str] = ("SUM(A1:A2)",),
    macro: bool = False,
    embedded: bool = False,
    external_links: bool = False,
    connections: bool = False,
) -> bytes:
    workbook = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<workbook xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"
        "<sheets><sheet name='Sheet1' sheetId='1' r:id='rId1'/></sheets>"
        "<definedNames><definedName name='Total'>Sheet1!$A$1</definedName></definedNames>"
        "</workbook>"
    )
    cells = "<row r='1'><c r='A1'><v>1</v></c></row>"
    formula_xml = "".join(f"<row><c><f>{formula}</f></c></row>" for formula in formulas)
    sheet = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<worksheet xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'>"
        f"<sheetData>{cells}{formula_xml}</sheetData></worksheet>"
    )
    content_types = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
        + (
            "<Override PartName='/xl/vbaProject.bin' "
            "ContentType='application/vnd.ms-office.vbaProject'/>"
            if macro
            else ""
        )
        + "</Types>"
    )
    members: dict[str, bytes | str] = {
        "[Content_Types].xml": content_types,
        "xl/workbook.xml": workbook,
        "xl/_rels/workbook.xml.rels": (
            "<?xml version='1.0' encoding='UTF-8'?>"
            "<Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
            "<Relationship Id='rId1' Type='worksheet' Target='worksheets/sheet1.xml'/>"
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": sheet,
    }
    if macro:
        members["xl/vbaProject.bin"] = b"\x00macro"
    if embedded:
        members["xl/embeddings/oleObject1.bin"] = b"OLE"
    if external_links:
        members["xl/externalLinks/externalLink1.xml"] = _xml("<externalLink/>")
        members["xl/externalLinks/_rels/externalLink1.xml.rels"] = _xml(
            "<Relationships><Relationship Id='rId1' Type='externalLinkPath' "
            "Target='https://example.invalid/book.xlsx' TargetMode='External'/></Relationships>"
        )
    if connections:
        members["xl/connections.xml"] = _xml("<connections/>")
    return zip_bytes(members)


def make_odf(
    kind: str,
    *,
    scripts: bool = False,
    embedded: bool = False,
    external: bool = False,
    encryption: bool = False,
) -> bytes:
    media_types = {
        "odt": "application/vnd.oasis.opendocument.text",
        "ods": "application/vnd.oasis.opendocument.spreadsheet",
        "odp": "application/vnd.oasis.opendocument.presentation",
    }
    body = "<text:p>Hello</text:p><table:table/>"
    if scripts:
        body += "<office:script>Basic</office:script>"
    if embedded:
        body += "<draw:object>payload</draw:object>"
    if external:
        body += "<text:a xlink:href='https://example.invalid/x'>link</text:a>"
    content = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<office:document-content "
        "xmlns:office='urn:oasis:names:tc:opendocument:xmlns:office:1.0' "
        "xmlns:text='urn:oasis:names:tc:opendocument:xmlns:text:1.0' "
        "xmlns:table='urn:oasis:names:tc:opendocument:xmlns:table:1.0' "
        "xmlns:draw='urn:oasis:names:tc:opendocument:xmlns:drawing:1.0' "
        "xmlns:xlink='http://www.w3.org/1999/xlink'>"
        f"<office:body>{body}</office:body></office:document-content>"
    )
    metadata = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<office:document-meta "
        "xmlns:office='urn:oasis:names:tc:opendocument:xmlns:office:1.0' "
        "xmlns:dc='http://purl.org/dc/elements/1.1/'>"
        "<office:meta><dc:title>Sample</dc:title><dc:creator>DocHazard</dc:creator>"
        "</office:meta></office:document-meta>"
    )
    encryption_entry = "<manifest:encryption-data/>" if encryption else ""
    manifest = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<manifest:manifest "
        "xmlns:manifest='urn:oasis:names:tc:opendocument:xmlns:manifest:1.0'>"
        "<manifest:file-entry manifest:full-path='/' "
        f"manifest:media-type='{media_types[kind]}'/>{encryption_entry}</manifest:manifest>"
    )
    members: dict[str, bytes | str] = {
        "mimetype": media_types[kind],
        "content.xml": content,
        "meta.xml": metadata,
        "META-INF/manifest.xml": manifest,
    }
    if scripts:
        members["Basic/Standard/Module1.xml"] = _xml("<module>Basic</module>")
    return zip_bytes(members)


def make_epub(
    *,
    scripts: bool = False,
    remote: bool = False,
    scripted_property: bool = False,
    encryption: bool = False,
) -> bytes:
    container = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<container xmlns='urn:oasis:names:tc:opendocument:xmlns:container'>"
        "<rootfiles><rootfile full-path='OEBPS/content.opf' "
        "media-type='application/oebps-package+xml'/></rootfiles></container>"
    )
    remote_item = (
        "<item id='remote' href='https://example.invalid/x.xhtml' media-type='application/xhtml+xml'/>"
        if remote
        else ""
    )
    property_item = (
        "<item id='scripted' href='scripted.js' media-type='application/javascript' "
        "properties='scripted'/>"
        if scripted_property
        else ""
    )
    opf = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<package xmlns='http://www.idpf.org/2007/opf' version='3.0' unique-identifier='id'>"
        "<metadata xmlns:dc='http://purl.org/dc/elements/1.1/'>"
        "<dc:title>Sample Book</dc:title><dc:language>en</dc:language>"
        "<dc:identifier id='id'>urn:uuid:sample</dc:identifier></metadata>"
        "<manifest><item id='c1' href='chapter1.xhtml' media-type='application/xhtml+xml'/>"
        f"{remote_item}{property_item}</manifest>"
        "<spine><itemref idref='c1'/></spine></package>"
    )
    body = "<p>Hello</p>"
    if scripts:
        body += "<script>alert(1)</script>"
    chapter = (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<html xmlns='http://www.w3.org/1999/xhtml'><body>"
        f"{body}</body></html>"
    )
    members: dict[str, bytes | str] = {
        "mimetype": "application/epub+zip",
        "META-INF/container.xml": container,
        "OEBPS/content.opf": opf,
        "OEBPS/chapter1.xhtml": chapter,
    }
    if scripted_property:
        members["OEBPS/scripted.js"] = b"alert(1)"
    if encryption:
        members["META-INF/encryption.xml"] = _xml("<encryption/>")
    return zip_bytes(members)


def make_gzip(payload: bytes, *, garbage: bytes = b"", truncated: bool = False) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as handle:
        handle.write(payload)
    data = buffer.getvalue()
    if truncated:
        data = data[:-6]
    return data + garbage
