from __future__ import annotations

import zlib
from datetime import UTC, datetime
from typing import Any

from dochazard.formats.base import (
    BaseFormatAdapter,
    check_payload,
    error,
    info,
    report_for,
    warning,
)
from dochazard.formats.detection import magic_format
from dochazard.formats.models import (
    ContainerEntry,
    Finding,
    FormatCapability,
    InspectionLimits,
    InspectionReport,
)

__all__ = ["ADAPTERS", "GzipAdapter", "TarAdapter", "tar_checksum_ok"]

_ARCHIVE_CAPABILITIES = frozenset(
    {
        FormatCapability.DETECT,
        FormatCapability.INSPECT,
        FormatCapability.METADATA,
        FormatCapability.EMBEDDED_CONTENT,
        FormatCapability.ARCHIVE,
        FormatCapability.CHECKSUM,
    }
)
_GZIP_FLAGS = {
    0x01: "text",
    0x02: "header-crc",
    0x04: "extra",
    0x08: "filename",
    0x10: "comment",
}
_TAR_TYPE_NAMES = {
    "0": "regular",
    "\x00": "regular",
    "1": "hardlink",
    "2": "symlink",
    "3": "character-device",
    "4": "block-device",
    "5": "directory",
    "6": "fifo",
    "7": "contiguous",
    "x": "pax-extended",
    "g": "pax-global",
    "L": "gnu-longname",
    "K": "gnu-longlink",
    "S": "gnu-sparse",
}


class GzipAdapter(BaseFormatAdapter):
    format_id = "gzip"
    name = "GZIP compressed stream"
    extensions = (".gz", ".gzip", ".tgz")
    mime_types = ("application/gzip", "application/x-gzip")
    capabilities = _ARCHIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        return 100 if data.startswith(b"\x1f\x8b") else 0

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
        if len(payload) < 18 or not payload.startswith(b"\x1f\x8b"):
            findings.append(error("gzip-header", "missing or truncated GZIP header"))
            return report_for(self, payload, detected=False, findings=findings)

        method = payload[2]
        flags = payload[3]
        mtime = int.from_bytes(payload[4:8], "little")
        metadata.update(
            {
                "method": "deflate" if method == 8 else f"unknown-{method}",
                "flags": [name for bit, name in _GZIP_FLAGS.items() if flags & bit],
                "mtime": mtime,
                "mtime_iso": (datetime.fromtimestamp(mtime, tz=UTC).isoformat() if mtime else None),
                "extra_flags": payload[8],
                "operating_system": payload[9],
            }
        )
        if method != 8:
            findings.append(error("gzip-method", f"unsupported GZIP method {method}"))
        if flags & 0xE0:
            findings.append(warning("gzip-reserved-flags", "GZIP header uses reserved flag bits"))

        position = 10
        if flags & 0x04:
            if position + 2 > len(payload):
                findings.append(error("gzip-truncated-extra", "truncated GZIP extra field"))
                return report_for(
                    self, payload, detected=True, metadata=metadata, findings=findings
                )
            extra_length = int.from_bytes(payload[position : position + 2], "little")
            position += 2
            if position + extra_length > len(payload):
                findings.append(error("gzip-truncated-extra", "truncated GZIP extra field"))
                return report_for(
                    self, payload, detected=True, metadata=metadata, findings=findings
                )
            metadata["extra_bytes"] = extra_length
            position += extra_length
        if flags & 0x08:
            name, updated = _cstring(payload, position)
            if updated is None:
                findings.append(error("gzip-truncated-name", "unterminated GZIP filename"))
                return report_for(
                    self, payload, detected=True, metadata=metadata, findings=findings
                )
            metadata["filename"] = name
            position = updated
        if flags & 0x10:
            comment, updated = _cstring(payload, position)
            if updated is None:
                findings.append(error("gzip-truncated-comment", "unterminated GZIP comment"))
                return report_for(
                    self, payload, detected=True, metadata=metadata, findings=findings
                )
            metadata["comment"] = comment
            position = updated
        if flags & 0x02:
            if position + 2 > len(payload):
                findings.append(error("gzip-truncated-header-crc", "truncated GZIP header CRC"))
                return report_for(
                    self, payload, detected=True, metadata=metadata, findings=findings
                )
            stored = int.from_bytes(payload[position : position + 2], "little")
            computed = zlib.crc32(payload[:position]) & 0xFFFF
            metadata["header_crc_ok"] = stored == computed
            if stored != computed:
                findings.append(warning("gzip-header-crc", "GZIP header CRC does not match"))
            position += 2

        inflater = zlib.decompressobj(-zlib.MAX_WBITS)
        output = b""
        decompression_error: str | None = None
        try:
            output = inflater.decompress(payload[position:], limits.max_uncompressed_bytes + 1)
        except zlib.error as exc:
            decompression_error = str(exc)
        output_truncated = len(output) > limits.max_uncompressed_bytes
        if output_truncated:
            output = output[: limits.max_uncompressed_bytes]
        metadata["decompressed_bytes"] = len(output)
        metadata["compression_ratio"] = (
            round(len(output) / max(len(payload), 1), 2) if output else 0.0
        )
        if decompression_error is not None:
            findings.append(
                error("gzip-decompress", f"cannot decompress GZIP stream: {decompression_error}")
            )
        elif not inflater.eof:
            findings.append(
                warning(
                    "gzip-truncated",
                    "GZIP stream did not reach its end marker",
                )
            )
        if output_truncated:
            findings.append(
                warning(
                    "gzip-size-limit",
                    f"decompression stopped at {limits.max_uncompressed_bytes} bytes",
                )
            )
        if inflater.eof and not output_truncated:
            unused = inflater.unused_data
            if len(unused) < 8:
                findings.append(warning("gzip-truncated", "GZIP stream has no complete trailer"))
            else:
                stored_crc = int.from_bytes(unused[0:4], "little")
                stored_size = int.from_bytes(unused[4:8], "little")
                computed_crc = zlib.crc32(output) & 0xFFFFFFFF
                metadata["crc32_ok"] = stored_crc == computed_crc
                metadata["isize_ok"] = stored_size == (len(output) & 0xFFFFFFFF)
                if stored_crc != computed_crc:
                    findings.append(error("gzip-crc", "GZIP payload CRC does not match"))
                if stored_size != (len(output) & 0xFFFFFFFF):
                    findings.append(
                        warning("gzip-size", "GZIP declared size does not match output")
                    )
                trailing = unused[8:]
                if trailing:
                    findings.append(
                        info(
                            "gzip-trailing-data",
                            f"{len(trailing)} bytes follow the GZIP member",
                        )
                    )
                    metadata["trailing_bytes"] = len(trailing)
        nested = magic_format(output[:4096]) if output else None
        if nested in {"gzip", "tar", "zip"}:
            metadata["nested_format"] = nested
            metadata["max_nesting"] = limits.max_nesting
            findings.append(
                info("gzip-nested-archive", f"decompressed content is a {nested} archive")
            )
        if output and len(output) / max(len(payload), 1) > 1000:
            findings.append(
                warning("gzip-compression-ratio", "GZIP compression ratio exceeds 1000:1")
            )
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"header_bytes": position, "stream_bytes": len(payload) - position},
            findings=findings,
        )


def _cstring(data: bytes, position: int) -> tuple[str, int | None]:
    end = data.find(b"\x00", position)
    if end < 0:
        return "", None
    return data[position:end].decode("utf-8", "replace")[:512], end + 1


def _tar_number(field: bytes) -> int | None:
    if not field:
        return None
    if field[0] & 0x80:
        value = int.from_bytes(field, "big", signed=True)
        return value
    cleaned = field.replace(b"\x00", b" ").strip()
    if not cleaned:
        return 0
    try:
        return int(cleaned, 8)
    except ValueError:
        return None


def _tar_name(field: bytes) -> str:
    return field.split(b"\x00", 1)[0].decode("utf-8", "replace")


def tar_checksum_ok(block: bytes) -> bool:
    if len(block) < 512:
        return False
    stored = _tar_number(block[148:156])
    if stored is None:
        return False
    total = sum(block[:148]) + 8 * 32 + sum(block[156:512])
    return stored == total


def _parse_pax(record: bytes) -> dict[str, str]:
    values: dict[str, str] = {}
    position = 0
    while position < len(record):
        space = record.find(b" ", position)
        if space < 0:
            break
        try:
            length = int(record[position:space])
        except ValueError:
            break
        if length <= 0 or position + length > len(record):
            break
        chunk = record[position : position + length]
        body = chunk[space - position + 1 :].rstrip(b"\n")
        if b"=" in body:
            key, value = body.split(b"=", 1)
            values[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")[:1024]
        position += length
    return values


class TarAdapter(BaseFormatAdapter):
    format_id = "tar"
    name = "TAR archive"
    extensions = (".tar",)
    mime_types = ("application/x-tar",)
    capabilities = _ARCHIVE_CAPABILITIES

    def sniff(self, data: bytes) -> int:
        if len(data) < 512:
            return 0
        if data[257:262] == b"ustar":
            return 100
        return 80 if tar_checksum_ok(data[:512]) else 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        limits = limits or InspectionLimits()
        payload = check_payload(data, limits)
        findings: list[Finding] = []
        entries: list[ContainerEntry] = []
        records: list[dict[str, Any]] = []
        metadata: dict[str, Any] = {}
        if len(payload) < 512:
            findings.append(error("tar-header", "TAR payload is smaller than one header block"))
            return report_for(self, payload, detected=False, findings=findings)
        if not tar_checksum_ok(payload[:512]):
            findings.append(error("tar-checksum", "first TAR header checksum does not match"))
            return report_for(self, payload, detected=False, findings=findings)

        position = 0
        long_name: str | None = None
        long_link: str | None = None
        pax: dict[str, str] = {}
        pax_global: dict[str, str] = {}
        archive_format = "v7"
        saw_pax = False
        total_payload = 0
        nested: list[dict[str, str]] = []
        ended = False
        trailing = 0
        while position + 512 <= len(payload):
            if len(records) >= limits.max_entries:
                findings.append(warning("tar-entry-limit", "TAR entry limit reached"))
                break
            block = payload[position : position + 512]
            if not any(block):
                ended = True
                position += 512
                break
            if not tar_checksum_ok(block):
                findings.append(
                    error(
                        "tar-header-checksum",
                        f"TAR header checksum does not match at offset {position}",
                        location=f"offset {position}",
                    )
                )
                break
            stored_name = _tar_name(block[0:100])
            prefix = _tar_name(block[345:500])
            if prefix:
                stored_name = f"{prefix}/{stored_name}"
            size = _tar_number(block[124:136])
            if size is None or size < 0:
                findings.append(
                    error(
                        "tar-size",
                        f"TAR entry has an invalid size at offset {position}",
                    )
                )
                break
            typeflag = block[156:157].decode("latin-1")
            linkname = _tar_name(block[157:257])
            magic = block[257:263]
            if magic.startswith(b"ustar"):
                archive_format = "ustar"
            data_start = position + 512
            data_end = data_start + size
            padded_end = data_start + ((size + 511) // 512) * 512
            if padded_end > len(payload):
                findings.append(
                    error(
                        "tar-truncated-entry",
                        f"TAR entry data extends beyond the payload at offset {position}",
                    )
                )
                break
            if typeflag in {"L", "K"}:
                raw = payload[data_start:data_end].split(b"\x00", 1)[0]
                value = raw.decode("utf-8", "replace")
                if typeflag == "L":
                    long_name = value
                else:
                    long_link = value
                position = padded_end
                continue
            if typeflag == "x":
                pax.update(_parse_pax(payload[data_start:data_end]))
                saw_pax = True
                position = padded_end
                continue
            if typeflag == "g":
                pax_global.update(_parse_pax(payload[data_start:data_end]))
                saw_pax = True
                position = padded_end
                continue
            name = long_name or pax.get("path") or stored_name
            link = long_link or pax.get("linkpath") or linkname
            effective_size = int(pax.get("size", size))
            total_payload += effective_size
            flags: list[str] = []
            normalised = name.replace("\\", "/")
            if normalised.startswith("/"):
                flags.append("absolute-path")
            if any(component == ".." for component in normalised.split("/")):
                flags.append("path-traversal")
            if typeflag in {"1", "2"} or link:
                flags.append("link")
            if typeflag in {"3", "4"}:
                flags.append("device")
            if typeflag == "S":
                flags.append("sparse")
            header = payload[data_start : min(data_start + 512, data_end)]
            nested_format = magic_format(header) if header else None
            if nested_format in {"gzip", "tar", "zip"}:
                flags.append("nested-archive")
                nested.append({"name": name, "format": nested_format})
            if "path-traversal" in flags:
                findings.append(
                    warning("tar-path-traversal", f"TAR member escapes its root: {name!r}")
                )
            if "absolute-path" in flags:
                findings.append(
                    warning("tar-absolute-path", f"TAR member uses an absolute path: {name!r}")
                )
            if typeflag == "2":
                findings.append(warning("tar-symlink", f"TAR member is a symlink: {name!r}"))
            if typeflag == "1":
                findings.append(warning("tar-hardlink", f"TAR member is a hardlink: {name!r}"))
            if typeflag in {"3", "4", "6"}:
                findings.append(
                    warning("tar-special-file", f"TAR member is a special file: {name!r}")
                )
            if typeflag == "S":
                findings.append(warning("tar-sparse", f"TAR member uses sparse encoding: {name!r}"))
            entry = ContainerEntry(
                name=name or "<unnamed>",
                size=effective_size,
                method=_TAR_TYPE_NAMES.get(typeflag, f"type-{typeflag}"),
                flags=tuple(flags),
            )
            entries.append(entry)
            records.append(
                {
                    "name": entry.name,
                    "type": entry.method,
                    "size": effective_size,
                    "mode": _tar_number(block[100:108]),
                    "uid": _tar_number(block[108:116]),
                    "gid": _tar_number(block[116:124]),
                    "mtime": _tar_number(block[136:148]),
                    "linkname": link[:512] or None,
                    "flags": list(flags),
                }
            )
            long_name = None
            long_link = None
            pax = {}
            position = padded_end
        if not ended:
            findings.append(warning("tar-end", "TAR archive has no end-of-archive marker"))
        if position < len(payload):
            remainder = payload[position:]
            if any(remainder):
                trailing = len(remainder) - len(remainder.rstrip(b"\x00"))
                findings.append(
                    warning(
                        "tar-trailing-data",
                        f"{len(remainder)} bytes follow the TAR end marker",
                    )
                )
        if total_payload > limits.max_uncompressed_bytes:
            findings.append(
                warning(
                    "tar-size-limit",
                    f"TAR payload totals {total_payload} bytes; "
                    f"limit is {limits.max_uncompressed_bytes}",
                )
            )
        if nested:
            metadata["nested_archives"] = nested
            metadata["max_nesting"] = limits.max_nesting
            findings.append(
                info("tar-nested-archive", f"{len(nested)} nested archive member(s) found")
            )
        metadata.update(
            {
                "format": "pax" if saw_pax else archive_format,
                "entry_count": len(entries),
                "payload_bytes": total_payload,
                "trailing_zero_bytes": trailing,
            }
        )
        return report_for(
            self,
            payload,
            detected=True,
            metadata=metadata,
            structure={"entries": records, "types": _type_counts(records)},
            findings=findings,
            entries=tuple(entries),
        )


def _type_counts(records: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for record in records:
        key = str(record.get("type"))
        counts[key] = counts.get(key, 0) + 1
    return counts


ADAPTERS = (
    GzipAdapter(),
    TarAdapter(),
)
