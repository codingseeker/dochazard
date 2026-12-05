from __future__ import annotations

import struct
import zlib
from typing import Any

from dochazard.formats.base import (
    BaseFormatAdapter,
    check_payload,
    error,
    report_for,
    warning,
)
from dochazard.formats.models import (
    Finding,
    FormatCapability,
    InspectionLimits,
    InspectionReport,
)

__all__ = [
    "ADAPTERS",
    "BmpAdapter",
    "GifAdapter",
    "JpegAdapter",
    "PngAdapter",
    "TiffAdapter",
    "WebpAdapter",
]

_IMAGE_CAPABILITIES = frozenset(
    {
        FormatCapability.DETECT,
        FormatCapability.INSPECT,
        FormatCapability.METADATA,
    }
)


def _be16(data: bytes, offset: int) -> int:
    return int(struct.unpack_from(">H", data, offset)[0])


def _be32(data: bytes, offset: int) -> int:
    return int(struct.unpack_from(">I", data, offset)[0])


def _le16(data: bytes, offset: int) -> int:
    return int(struct.unpack_from("<H", data, offset)[0])


def _le32(data: bytes, offset: int) -> int:
    return int(struct.unpack_from("<I", data, offset)[0])


def _le24(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 3], "little")


def _inflate_bounded(payload: bytes, limit: int) -> bytes | None:
    try:
        inflater = zlib.decompressobj()
        decoded = inflater.decompress(payload, limit)
    except zlib.error:
        return None
    if inflater.unconsumed_tail:
        return None
    return decoded


def _truncate(value: str | bytes, limit: int = 256) -> str:
    text = value.decode("utf-8", "replace") if isinstance(value, bytes) else value
    return text[:limit]


class PngAdapter(BaseFormatAdapter):
    format_id = "png"
    name = "PNG image"
    extensions = (".png",)
    mime_types = ("image/png",)
    capabilities = _IMAGE_CAPABILITIES | frozenset({FormatCapability.CHECKSUM})

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith(b"\x89PNG\r\n\x1a\n") else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        metadata: dict[str, Any] = {}
        chunks: list[dict[str, Any]] = []
        texts: list[dict[str, str]] = []

        if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
            findings.append(error("png-signature", "missing PNG signature"))
            return report_for(self, payload, detected=False, findings=findings)

        position = 8
        seen_iend = False
        seen_ihdr = False
        while position + 12 <= len(payload):
            if len(chunks) >= limits.max_entries:
                findings.append(warning("png-chunk-limit", "PNG chunk limit reached"))
                break
            length = _be32(payload, position)
            chunk_type = payload[position + 4 : position + 8]
            start = position + 8
            end = start + length
            crc_offset = end
            if end + 4 > len(payload):
                findings.append(
                    error(
                        "png-truncated-chunk",
                        f"chunk {chunk_type!r} extends beyond the payload",
                        location=f"offset {position}",
                    )
                )
                break
            chunk_data = payload[start:end]
            stored_crc = _be32(payload, crc_offset)
            computed_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
            crc_ok = stored_crc == computed_crc
            record = {
                "type": chunk_type.decode("latin-1"),
                "length": length,
                "offset": position,
                "crc_ok": crc_ok,
            }
            chunks.append(record)
            if not crc_ok:
                findings.append(
                    warning(
                        "png-crc-mismatch",
                        f"chunk {chunk_type!r} CRC does not match",
                        location=f"offset {position}",
                    )
                )
            if not seen_ihdr and chunk_type != b"IHDR":
                findings.append(warning("png-ihdr-order", "the first PNG chunk is not IHDR"))
            if chunk_type == b"IHDR":
                seen_ihdr = True
                if length != 13:
                    findings.append(error("png-ihdr-length", "IHDR chunk must contain 13 bytes"))
                else:
                    width = _be32(chunk_data, 0)
                    height = _be32(chunk_data, 4)
                    bit_depth = chunk_data[8]
                    colour_type = chunk_data[9]
                    compression = chunk_data[10]
                    filter_method = chunk_data[11]
                    interlace = chunk_data[12]
                    if width == 0 or height == 0:
                        findings.append(
                            error("png-zero-dimension", "PNG dimensions must be non-zero")
                        )
                    metadata.update(
                        {
                            "width": width,
                            "height": height,
                            "bit_depth": bit_depth,
                            "colour_type": colour_type,
                            "compression": compression,
                            "filter_method": filter_method,
                            "interlace": interlace,
                        }
                    )
            elif chunk_type == b"tEXt":
                if b"\x00" in chunk_data:
                    keyword, text = chunk_data.split(b"\x00", 1)
                    texts.append({"keyword": _truncate(keyword, 64), "text": _truncate(text)})
            elif chunk_type == b"zTXt":
                if b"\x00" in chunk_data:
                    keyword, rest = chunk_data.split(b"\x00", 1)
                    if len(rest) >= 1:
                        decoded = _inflate_bounded(rest[1:], limits.max_text_bytes)
                        if decoded is None:
                            findings.append(
                                warning(
                                    "png-text-invalid",
                                    f"compressed text chunk {keyword!r} could not be decoded",
                                )
                            )
                        else:
                            texts.append(
                                {"keyword": _truncate(keyword, 64), "text": _truncate(decoded)}
                            )
            elif chunk_type == b"iTXt":
                parts = chunk_data.split(b"\x00", 5)
                if len(parts) == 6:
                    keyword = parts[0]
                    compressed = parts[1] == b"\x01"
                    body = parts[5]
                    if compressed:
                        decoded = _inflate_bounded(body, limits.max_text_bytes)
                        body = decoded if decoded is not None else b""
                    texts.append({"keyword": _truncate(keyword, 64), "text": _truncate(body)})
            elif chunk_type == b"pHYs" and length == 9:
                metadata["physical_pixels_per_unit"] = {
                    "x": _be32(chunk_data, 0),
                    "y": _be32(chunk_data, 4),
                    "unit": chunk_data[8],
                }
            elif chunk_type == b"gAMA" and length == 4:
                metadata["gamma"] = _be32(chunk_data, 0)
            elif chunk_type == b"tIME" and length == 7:
                metadata["timestamp"] = {
                    "year": _be16(chunk_data, 0),
                    "month": chunk_data[2],
                    "day": chunk_data[3],
                    "hour": chunk_data[4],
                    "minute": chunk_data[5],
                    "second": chunk_data[6],
                }
            elif chunk_type == b"iCCP":
                metadata["icc_profile_bytes"] = length
            elif chunk_type == b"eXIf":
                metadata["exif_bytes"] = length
            elif chunk_type == b"IEND":
                seen_iend = True
                position = crc_offset + 4
                break
            elif chunk_type[:1].isupper() and chunk_type not in {
                b"IHDR",
                b"PLTE",
                b"IDAT",
                b"IEND",
            }:
                findings.append(
                    warning(
                        "png-unknown-critical-chunk",
                        f"unknown critical chunk {chunk_type!r}",
                    )
                )
            position = crc_offset + 4

        if not seen_ihdr:
            findings.append(error("png-missing-ihdr", "PNG has no IHDR chunk"))
        if not seen_iend:
            findings.append(error("png-missing-iend", "PNG has no IEND chunk"))
        if seen_iend and position < len(payload):
            findings.append(
                warning(
                    "png-trailing-data",
                    f"{len(payload) - position} bytes follow IEND",
                )
            )
        if not any(chunk["type"] == "IDAT" for chunk in chunks):
            findings.append(warning("png-no-image-data", "PNG has no IDAT chunk"))
        metadata["text_chunks"] = texts
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"chunks": chunks, "chunk_count": len(chunks)},
            findings=findings,
        )


_JPEG_SOF = {
    0xC0,
    0xC1,
    0xC2,
    0xC3,
    0xC5,
    0xC6,
    0xC7,
    0xC9,
    0xCA,
    0xCB,
    0xCD,
    0xCE,
    0xCF,
}
_JPEG_STANDALONE = {0xD8, 0xD9, 0x01, *range(0xD0, 0xD8)}


class JpegAdapter(BaseFormatAdapter):
    format_id = "jpeg"
    name = "JPEG image"
    extensions = (".jpg", ".jpeg", ".jpe")
    mime_types = ("image/jpeg",)
    capabilities = _IMAGE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith(b"\xff\xd8\xff") else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        markers: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {}

        if not payload.startswith(b"\xff\xd8"):
            findings.append(error("jpeg-soi", "missing JPEG start-of-image marker"))
            return report_for(self, payload, detected=False, findings=findings)

        markers.append({"marker": "FFD8", "offset": 0, "length": 0})
        position = 2
        seen_eoi = False
        while position < len(payload):
            if len(markers) >= limits.max_entries:
                findings.append(warning("jpeg-marker-limit", "JPEG marker limit reached"))
                break
            if payload[position] != 0xFF:
                findings.append(
                    error(
                        "jpeg-marker-sync",
                        "expected a JPEG marker",
                        location=f"offset {position}",
                    )
                )
                break
            marker_offset = position
            while position < len(payload) and payload[position] == 0xFF:
                position += 1
            if position >= len(payload):
                findings.append(error("jpeg-truncated-marker", "truncated JPEG marker"))
                break
            marker = payload[position]
            position += 1
            if marker in _JPEG_STANDALONE:
                markers.append(
                    {
                        "marker": f"FF{marker:02X}",
                        "offset": marker_offset,
                        "length": 0,
                    }
                )
                if marker == 0xD9:
                    seen_eoi = True
                    break
                continue
            if position + 2 > len(payload):
                findings.append(error("jpeg-truncated-length", "truncated JPEG segment length"))
                break
            length = _be16(payload, position)
            if length < 2:
                findings.append(
                    error("jpeg-invalid-length", f"invalid JPEG segment length {length}")
                )
                break
            segment_end = position + length
            if segment_end > len(payload):
                findings.append(
                    error(
                        "jpeg-truncated-segment",
                        f"segment FF{marker:02X} extends beyond the payload",
                        location=f"offset {marker_offset}",
                    )
                )
                break
            segment = payload[position + 2 : segment_end]
            markers.append(
                {
                    "marker": f"FF{marker:02X}",
                    "offset": marker_offset,
                    "length": length,
                }
            )
            position = segment_end

            if marker in _JPEG_SOF and len(segment) >= 6:
                metadata["precision"] = segment[0]
                metadata["height"] = _be16(segment, 1)
                metadata["width"] = _be16(segment, 3)
                metadata["components"] = segment[5]
                metadata["frame_marker"] = f"FF{marker:02X}"
            elif marker == 0xE0 and segment.startswith(b"JFIF\x00") and len(segment) >= 12:
                metadata["jfif"] = {
                    "version": f"{segment[5]}.{segment[6]:02d}",
                    "density_units": segment[7],
                    "x_density": _be16(segment, 8),
                    "y_density": _be16(segment, 10),
                }
            elif marker == 0xE1 and segment.startswith(b"Exif\x00\x00"):
                metadata["exif_bytes"] = len(segment) - 6
            elif marker == 0xE1 and segment.startswith(b"http://ns.adobe.com/xap/1.0/"):
                metadata["xmp_bytes"] = len(segment)
            elif marker == 0xE2 and segment.startswith(b"ICC_PROFILE\x00"):
                metadata["icc_profile_bytes"] = len(segment)
            elif marker == 0xEE and segment.startswith(b"Adobe"):
                metadata["adobe_app14"] = True
            elif marker == 0xFE:
                metadata.setdefault("comments", []).append(_truncate(segment))
            elif marker == 0xDA:
                scan_start = position
                position = _jpeg_scan_end(payload, position)
                metadata["scan_bytes"] = position - scan_start

        if "width" not in metadata:
            findings.append(error("jpeg-no-frame", "JPEG has no frame header"))
        if not seen_eoi:
            findings.append(error("jpeg-missing-eoi", "JPEG has no end-of-image marker"))
        if seen_eoi and position < len(payload):
            findings.append(
                warning(
                    "jpeg-trailing-data",
                    f"{len(payload) - position} bytes follow the end-of-image marker",
                )
            )
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"markers": markers, "marker_count": len(markers)},
            findings=findings,
        )


def _jpeg_scan_end(data: bytes, position: int) -> int:
    index = position
    while index + 1 < len(data):
        if data[index] == 0xFF:
            following = data[index + 1]
            if following == 0x00 or 0xD0 <= following <= 0xD7:
                index += 2
                continue
            return index
        index += 1
    return len(data)


class GifAdapter(BaseFormatAdapter):
    format_id = "gif"
    name = "GIF image"
    extensions = (".gif",)
    mime_types = ("image/gif",)
    capabilities = _IMAGE_CAPABILITIES | frozenset({FormatCapability.CHECKSUM})

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith((b"GIF87a", b"GIF89a")) else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        metadata: dict[str, Any] = {}
        blocks: list[dict[str, Any]] = []

        if len(payload) < 13 or not payload.startswith((b"GIF87a", b"GIF89a")):
            findings.append(error("gif-header", "missing or truncated GIF header"))
            return report_for(self, payload, detected=False, findings=findings)

        metadata["version"] = payload[:6].decode("ascii")
        width = _le16(payload, 6)
        height = _le16(payload, 8)
        packed = payload[10]
        metadata.update(
            {
                "width": width,
                "height": height,
                "global_colour_table": bool(packed & 0x80),
                "colour_resolution": ((packed >> 4) & 0x07) + 1,
                "background_colour_index": payload[11],
                "pixel_aspect_ratio": payload[12],
            }
        )
        position = 13
        if packed & 0x80:
            table_size = 3 * (2 ** ((packed & 0x07) + 1))
            if position + table_size > len(payload):
                findings.append(error("gif-truncated-colour-table", "truncated colour table"))
            position += table_size

        frames = 0
        extensions: list[str] = []
        comments: list[str] = []
        introducer = -1
        while position < len(payload):
            if len(blocks) >= limits.max_entries:
                findings.append(warning("gif-block-limit", "GIF block limit reached"))
                break
            introducer = payload[position]
            block_offset = position
            position += 1
            if introducer == 0x3B:
                blocks.append({"type": "trailer", "offset": block_offset})
                break
            if introducer == 0x21:
                if position >= len(payload):
                    findings.append(error("gif-truncated-extension", "truncated extension"))
                    break
                label = payload[position]
                position += 1
                name = {
                    0xF9: "graphic-control",
                    0xFE: "comment",
                    0x01: "plain-text",
                    0xFF: "application",
                }.get(label, f"extension-{label:02X}")
                extensions.append(name)
                if label == 0xFF and position + 12 <= len(payload):
                    metadata.setdefault("application_ids", []).append(
                        _truncate(payload[position + 1 : position + 12], 16)
                    )
                if label == 0xF9 and position < len(payload):
                    block_size = payload[position]
                    if block_size >= 4 and position + 1 + block_size <= len(payload):
                        flags = payload[position + 1]
                        metadata["last_graphic_control"] = {
                            "disposal_method": (flags >> 2) & 0x07,
                            "user_input": bool(flags & 0x02),
                            "transparent": bool(flags & 0x01),
                            "delay_centiseconds": _le16(payload, position + 2),
                        }
                end, size, count = _gif_subblocks(payload, position)
                if end is None:
                    findings.append(
                        error(
                            "gif-truncated-subblocks",
                            f"truncated {name} sub-blocks",
                            location=f"offset {block_offset}",
                        )
                    )
                    break
                if label == 0xFE and size:
                    comments.append(_truncate(payload[position + 1 : position + 1 + size]))
                blocks.append(
                    {
                        "type": name,
                        "offset": block_offset,
                        "sub_blocks": count,
                        "data_bytes": size,
                    }
                )
                position = end
                continue
            if introducer == 0x2C:
                if position + 9 > len(payload):
                    findings.append(error("gif-truncated-image", "truncated image descriptor"))
                    break
                local_packed = payload[position + 8]
                frame = {
                    "type": "image",
                    "offset": block_offset,
                    "left": _le16(payload, position),
                    "top": _le16(payload, position + 2),
                    "width": _le16(payload, position + 4),
                    "height": _le16(payload, position + 6),
                    "local_colour_table": bool(local_packed & 0x80),
                    "interlaced": bool(local_packed & 0x40),
                }
                position += 9
                if local_packed & 0x80:
                    position += 3 * (2 ** ((local_packed & 0x07) + 1))
                if position >= len(payload):
                    findings.append(error("gif-truncated-image-data", "truncated image data"))
                    break
                position += 1
                end, size, count = _gif_subblocks(payload, position)
                if end is None:
                    findings.append(
                        error(
                            "gif-truncated-image-data",
                            "truncated image sub-blocks",
                            location=f"offset {block_offset}",
                        )
                    )
                    break
                frame["data_bytes"] = size
                frame["sub_blocks"] = count
                blocks.append(frame)
                frames += 1
                position = end
                continue
            findings.append(
                error(
                    "gif-unknown-block",
                    f"unknown GIF block introducer 0x{introducer:02X}",
                    location=f"offset {block_offset}",
                )
            )
            break

        metadata.update(
            {
                "frames": frames,
                "extensions": extensions,
                "comments": comments,
            }
        )
        if frames == 0:
            findings.append(warning("gif-no-frames", "GIF has no image frames"))
        if position < len(payload) and introducer != 0x3B:
            findings.append(warning("gif-trailing-data", "unparsed bytes follow the GIF data"))
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"blocks": blocks, "block_count": len(blocks)},
            findings=findings,
        )


def _gif_subblocks(data: bytes, position: int) -> tuple[int | None, int, int]:
    total = 0
    count = 0
    while position < len(data):
        size = data[position]
        position += 1
        if size == 0:
            return position, total, count
        if position + size > len(data):
            return None, total, count
        position += size
        total += size
        count += 1
    return None, total, count


class WebpAdapter(BaseFormatAdapter):
    format_id = "webp"
    name = "WebP image"
    extensions = (".webp",)
    mime_types = ("image/webp",)
    capabilities = _IMAGE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        return 100 if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP" else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        metadata: dict[str, Any] = {}
        chunks: list[dict[str, Any]] = []

        if not (len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP"):
            findings.append(error("webp-header", "missing WebP RIFF header"))
            return report_for(self, payload, detected=False, findings=findings)

        riff_size = _le32(payload, 4)
        declared = riff_size + 8
        if declared > len(payload):
            findings.append(
                error(
                    "webp-truncated",
                    f"RIFF header declares {declared} bytes but only {len(payload)} are present",
                )
            )
        elif declared < len(payload):
            findings.append(
                warning(
                    "webp-trailing-data",
                    f"{len(payload) - declared} bytes follow the RIFF container",
                )
            )

        position = 12
        frames = 0
        while position + 8 <= len(payload):
            if len(chunks) >= limits.max_entries:
                findings.append(warning("webp-chunk-limit", "WebP chunk limit reached"))
                break
            fourcc = payload[position : position + 4]
            size = _le32(payload, position + 4)
            start = position + 8
            end = start + size
            if end > len(payload):
                findings.append(
                    error(
                        "webp-truncated-chunk",
                        f"chunk {fourcc!r} extends beyond the payload",
                        location=f"offset {position}",
                    )
                )
                break
            body = payload[start:end]
            padded_end = end + (size & 1)
            if padded_end > len(payload):
                findings.append(
                    warning(
                        "webp-missing-padding",
                        f"chunk {fourcc!r} is missing its padding byte",
                    )
                )
                padded_end = end
            name = fourcc.decode("latin-1")
            chunks.append({"fourcc": name, "offset": position, "size": size})
            if fourcc == b"VP8X" and len(body) >= 10:
                flags = body[0]
                metadata["features"] = {
                    "icc": bool(flags & 0x20),
                    "alpha": bool(flags & 0x10),
                    "exif": bool(flags & 0x08),
                    "xmp": bool(flags & 0x04),
                    "animation": bool(flags & 0x02),
                }
                metadata["width"] = _le24(body, 4) + 1
                metadata["height"] = _le24(body, 7) + 1
            elif fourcc == b"VP8 " and len(body) >= 10:
                if body[3:6] == b"\x9d\x01\x2a":
                    metadata.setdefault("width", _le16(body, 6) & 0x3FFF)
                    metadata.setdefault("height", _le16(body, 8) & 0x3FFF)
            elif fourcc == b"VP8L" and len(body) >= 5 and body[0] == 0x2F:
                bits = _le32(body, 1)
                metadata.setdefault("width", (bits & 0x3FFF) + 1)
                metadata.setdefault("height", ((bits >> 14) & 0x3FFF) + 1)
            elif fourcc == b"ANIM" and len(body) >= 6:
                metadata["animation"] = {
                    "background": _le32(body, 0),
                    "loop_count": _le16(body, 4),
                }
            elif fourcc == b"ANMF" and len(body) >= 16:
                frames += 1
            elif fourcc == b"EXIF":
                metadata["exif_bytes"] = size
            elif fourcc == b"XMP ":
                metadata["xmp_bytes"] = size
            elif fourcc == b"ICCP":
                metadata["icc_profile_bytes"] = size
            elif fourcc == b"ALPH":
                metadata["alpha_bytes"] = size
            position = padded_end

        if "width" not in metadata:
            findings.append(error("webp-no-image", "WebP has no image bitstream"))
        metadata["frame_count"] = frames
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={
                "chunks": chunks,
                "chunk_count": len(chunks),
                "riff_size": riff_size,
            },
            findings=findings,
        )


_TIFF_TYPE_SIZES = {
    1: 1,
    2: 1,
    3: 2,
    4: 4,
    5: 8,
    6: 1,
    7: 1,
    8: 2,
    9: 4,
    10: 8,
    11: 4,
    12: 8,
    13: 4,
    16: 8,
    17: 8,
    18: 8,
}
_TIFF_TAGS = {
    254: "new_subfile_type",
    255: "subfile_type",
    256: "image_width",
    257: "image_length",
    258: "bits_per_sample",
    259: "compression",
    262: "photometric_interpretation",
    270: "image_description",
    271: "make",
    272: "model",
    273: "strip_offsets",
    274: "orientation",
    277: "samples_per_pixel",
    278: "rows_per_strip",
    279: "strip_byte_counts",
    282: "x_resolution",
    283: "y_resolution",
    296: "resolution_unit",
    305: "software",
    306: "datetime",
    315: "artist",
    322: "tile_width",
    323: "tile_length",
    324: "tile_offsets",
    325: "tile_byte_counts",
    330: "sub_ifds",
    338: "extra_samples",
    34665: "exif_ifd",
    34853: "gps_ifd",
    700: "xmp",
    33723: "iptc",
}
_TIFF_COMPRESSION = {
    1: "none",
    2: "ccitt-rle",
    3: "ccitt-group-3",
    4: "ccitt-group-4",
    5: "lzw",
    6: "jpeg-old",
    7: "jpeg",
    8: "deflate",
    32773: "packbits",
}


class TiffAdapter(BaseFormatAdapter):
    format_id = "tiff"
    name = "TIFF image"
    extensions = (".tif", ".tiff")
    mime_types = ("image/tiff",)
    capabilities = _IMAGE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")) else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        metadata: dict[str, Any] = {}
        ifds: list[dict[str, Any]] = []

        if len(payload) < 8 or payload[:2] not in {b"II", b"MM"}:
            findings.append(error("tiff-header", "missing TIFF header"))
            return report_for(self, payload, detected=False, findings=findings)
        endian = "<" if payload[:2] == b"II" else ">"
        magic = struct.unpack_from(f"{endian}H", payload, 2)[0]
        metadata["byte_order"] = "little" if endian == "<" else "big"
        metadata["variant"] = "bigtiff" if magic == 43 else "tiff"
        if magic == 43:
            findings.append(
                error("tiff-bigtiff", "BigTIFF inspection is not supported by this version")
            )
            return report_for(
                self,
                payload,
                detected=True,
                metadata=metadata,
                findings=findings,
            )
        if magic != 42:
            findings.append(error("tiff-magic", f"invalid TIFF magic number {magic}"))
            return report_for(self, payload, detected=False, findings=findings)

        offset = struct.unpack_from(f"{endian}I", payload, 4)[0]
        seen: set[int] = set()
        tags: dict[str, Any] = {}
        while offset and len(ifds) < limits.max_depth:
            if offset in seen:
                findings.append(warning("tiff-ifd-loop", f"IFD loop at offset {offset}"))
                break
            seen.add(offset)
            if offset + 2 > len(payload):
                findings.append(
                    error("tiff-ifd-offset", f"IFD offset {offset} is outside the file")
                )
                break
            entry_count = struct.unpack_from(f"{endian}H", payload, offset)[0]
            if entry_count > limits.max_entries:
                findings.append(warning("tiff-entry-limit", "TIFF entry limit reached"))
                break
            entries_start = offset + 2
            next_offset_position = entries_start + entry_count * 12
            if next_offset_position + 4 > len(payload):
                findings.append(error("tiff-truncated-ifd", f"IFD at offset {offset} is truncated"))
                break
            ifd: dict[str, Any] = {
                "offset": offset,
                "entries": entry_count,
                "index": len(ifds),
            }
            for index in range(entry_count):
                entry_offset = entries_start + index * 12
                tag, type_id, count = struct.unpack_from(f"{endian}HHI", payload, entry_offset)
                name = _TIFF_TAGS.get(tag, f"tag_{tag}")
                type_size = _TIFF_TYPE_SIZES.get(type_id)
                if type_size is None:
                    findings.append(
                        warning(
                            "tiff-unknown-type",
                            f"tag {tag} uses unknown TIFF type {type_id}",
                        )
                    )
                    continue
                total = type_size * count
                value_position = entry_offset + 8
                if total > 4:
                    value_position = struct.unpack_from(f"{endian}I", payload, entry_offset + 8)[0]
                    if value_position + total > len(payload):
                        findings.append(
                            warning(
                                "tiff-value-offset",
                                f"tag {tag} value extends outside the file",
                            )
                        )
                        continue
                if count <= 256 and total <= 1024:
                    value = _tiff_value(payload, endian, type_id, count, value_position)
                    if value is not None:
                        tags[name] = value
            next_offset = struct.unpack_from(f"{endian}I", payload, next_offset_position)[0]
            ifd["next_offset"] = next_offset
            ifds.append(ifd)
            offset = next_offset

        if not ifds:
            findings.append(error("tiff-no-ifd", "TIFF has no readable IFD"))
        if "image_width" in tags:
            metadata["width"] = tags["image_width"]
        if "image_length" in tags:
            metadata["height"] = tags["image_length"]
        for key in (
            "make",
            "model",
            "software",
            "datetime",
            "artist",
            "image_description",
            "orientation",
            "bits_per_sample",
            "samples_per_pixel",
            "compression",
            "photometric_interpretation",
        ):
            if key in tags:
                metadata[key] = tags[key]
        compression = tags.get("compression")
        if isinstance(compression, int):
            metadata["compression_name"] = _TIFF_COMPRESSION.get(
                compression, f"unknown-{compression}"
            )
        metadata["ifd_count"] = len(ifds)
        if offset:
            findings.append(
                warning("tiff-ifd-limit", "TIFF IFD chain exceeded the inspection limit")
            )
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"ifds": ifds, "tags": tags},
            findings=findings,
        )


def _tiff_value(
    data: bytes,
    endian: str,
    type_id: int,
    count: int,
    position: int,
) -> Any:
    if type_id == 2:
        raw = data[position : position + count]
        return _truncate(raw.rstrip(b"\x00"), 256)
    if type_id in {1, 6, 7}:
        byte_values = list(data[position : position + count])
        return byte_values[0] if count == 1 else byte_values
    if type_id in {3, 8}:
        code = "H" if type_id == 3 else "h"
        short_values = [
            int(value) for value in struct.unpack_from(f"{endian}{count}{code}", data, position)
        ]
        return short_values[0] if count == 1 else short_values
    if type_id in {4, 9, 13}:
        code = {4: "I", 9: "i", 13: "I"}[type_id]
        long_values = [
            int(value) for value in struct.unpack_from(f"{endian}{count}{code}", data, position)
        ]
        return long_values[0] if count == 1 else long_values
    if type_id in {5, 10}:
        code = "I" if type_id == 5 else "i"
        rational_values: list[float | None] = []
        for index in range(count):
            numerator, denominator = struct.unpack_from(
                f"{endian}{code}{code}", data, position + index * 8
            )
            rational_values.append(round(numerator / denominator, 6) if denominator else None)
        return rational_values[0] if count == 1 else rational_values
    if type_id in {11, 12}:
        code = "f" if type_id == 11 else "d"
        float_values = [
            float(value) for value in struct.unpack_from(f"{endian}{count}{code}", data, position)
        ]
        return float_values[0] if count == 1 else float_values
    return None


class BmpAdapter(BaseFormatAdapter):
    format_id = "bmp"
    name = "BMP image"
    extensions = (".bmp", ".dib")
    mime_types = ("image/bmp",)
    capabilities = _IMAGE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        return 100 if len(data) >= 18 and data.startswith(b"BM") else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        metadata: dict[str, Any] = {}
        if len(payload) < 18 or not payload.startswith(b"BM"):
            findings.append(error("bmp-signature", "missing BMP signature"))
            return report_for(self, payload, detected=False, findings=findings)

        file_size = _le32(payload, 2)
        pixel_offset = _le32(payload, 10)
        dib_size = _le32(payload, 14)
        metadata["declared_file_size"] = file_size
        metadata["pixel_data_offset"] = pixel_offset
        metadata["dib_header_size"] = dib_size
        if file_size and file_size != len(payload):
            findings.append(
                warning(
                    "bmp-size-mismatch",
                    f"header declares {file_size} bytes but the payload has {len(payload)}",
                )
            )
        if pixel_offset > len(payload):
            findings.append(error("bmp-pixel-offset", "pixel data offset is outside the payload"))

        width: int | None = None
        height: int | None = None
        bits_per_pixel: int | None = None
        compression = 0
        if dib_size == 12 and len(payload) >= 26:
            width = _le16(payload, 18)
            height = _le16(payload, 20)
            bits_per_pixel = _le16(payload, 24)
        elif dib_size >= 40 and len(payload) >= 54:
            width = struct.unpack_from("<i", payload, 18)[0]
            height = struct.unpack_from("<i", payload, 22)[0]
            bits_per_pixel = _le16(payload, 28)
            compression = _le32(payload, 30)
            metadata["image_size"] = _le32(payload, 34)
            metadata["horizontal_pixels_per_metre"] = struct.unpack_from("<i", payload, 38)[0]
            metadata["vertical_pixels_per_metre"] = struct.unpack_from("<i", payload, 42)[0]
            metadata["colours_used"] = _le32(payload, 46)
            metadata["important_colours"] = _le32(payload, 50)
        else:
            findings.append(
                error("bmp-dib-header", f"unsupported or truncated DIB header size {dib_size}")
            )

        if width is not None:
            metadata["width"] = abs(width)
        if height is not None:
            metadata["height"] = abs(height)
            metadata["top_down"] = height < 0
        if bits_per_pixel is not None:
            metadata["bits_per_pixel"] = bits_per_pixel
            if bits_per_pixel not in {1, 4, 8, 16, 24, 32}:
                findings.append(
                    warning(
                        "bmp-bit-depth",
                        f"unusual BMP bit depth {bits_per_pixel}",
                    )
                )
        metadata["compression"] = compression
        metadata["compression_name"] = {
            0: "rgb",
            1: "rle8",
            2: "rle4",
            3: "bitfields",
            4: "jpeg",
            5: "png",
            6: "alpha-bitfields",
        }.get(compression, f"unknown-{compression}")
        if compression not in {0, 1, 2, 3, 6}:
            findings.append(
                warning(
                    "bmp-embedded-image",
                    f"BMP uses compression {metadata['compression_name']}",
                )
            )
        if dib_size >= 40 and pixel_offset and pixel_offset > 14 + dib_size:
            palette_bytes = pixel_offset - (14 + dib_size)
            if bits_per_pixel is not None and bits_per_pixel <= 8:
                expected = (2**bits_per_pixel) * 4
                if palette_bytes > expected:
                    findings.append(
                        warning("bmp-palette-size", "BMP palette is larger than expected")
                    )
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"dib_header_size": dib_size},
            findings=findings,
        )


ADAPTERS = (
    PngAdapter(),
    JpegAdapter(),
    GifAdapter(),
    WebpAdapter(),
    TiffAdapter(),
    BmpAdapter(),
)
