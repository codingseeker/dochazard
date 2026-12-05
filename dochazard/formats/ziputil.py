from __future__ import annotations

import hashlib
import io
import mimetypes
import zlib
from dataclasses import dataclass
from typing import Any
from zipfile import BadZipFile, ZipFile, ZipInfo

from dochazard.formats.base import error, info, warning
from dochazard.formats.detection import magic_format
from dochazard.formats.models import (
    ContainerEntry,
    Finding,
    InspectionLimits,
)

__all__ = [
    "ZipInspection",
    "inspect_zip",
    "read_member",
    "safe_member_text",
    "zip_names",
]

_COMPRESSION_NAMES = {
    0: "store",
    8: "deflate",
    9: "deflate64",
    12: "bzip2",
    14: "lzma",
}
_SUPPORTED_METHODS = {0, 8, 12, 14}
_READ_CHUNK = 128 * 1024


@dataclass(frozen=True, slots=True)
class ZipInspection:
    entries: tuple[ContainerEntry, ...]
    findings: tuple[Finding, ...]
    metadata: dict[str, Any]


def _is_directory(info: ZipInfo) -> bool:
    return info.is_dir() or info.filename.endswith("/")


def _is_symlink(info: ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def _path_flags(name: str) -> tuple[str, ...]:
    flags: list[str] = []
    normalised = name.replace("\\", "/")
    if normalised.startswith("/"):
        flags.append("absolute-path")
    if len(normalised) >= 2 and normalised[1] == ":":
        flags.append("drive-path")
    if "\\" in name:
        flags.append("backslash-path")
    components = normalised.split("/")
    if any(component == ".." for component in components):
        flags.append("path-traversal")
    if not normalised.strip("/"):
        flags.append("empty-name")
    return tuple(flags)


def _media_type(name: str) -> str | None:
    guessed, _ = mimetypes.guess_type(name)
    return guessed


def _open_zip(data: bytes) -> ZipFile:
    return ZipFile(io.BytesIO(data))


def inspect_zip(data: bytes, limits: InspectionLimits) -> ZipInspection:
    findings: list[Finding] = []
    metadata: dict[str, Any] = {}
    try:
        archive = _open_zip(data)
    except (BadZipFile, OSError, ValueError) as exc:
        return ZipInspection(
            entries=(),
            findings=(error("zip-open", f"cannot read ZIP container: {exc}"),),
            metadata={"entry_count": 0},
        )
    with archive:
        infos = archive.infolist()
        metadata["entry_count"] = len(infos)
        metadata["archive_comment"] = archive.comment[:256].decode("utf-8", "replace")
        metadata["declared_uncompressed_bytes"] = sum(info.file_size for info in infos)
        metadata["declared_compressed_bytes"] = sum(info.compress_size for info in infos)
        if len(infos) > limits.max_entries:
            findings.append(
                warning(
                    "zip-entry-limit",
                    f"archive has {len(infos)} entries; limit is {limits.max_entries}",
                )
            )
            infos = infos[: limits.max_entries]
        total_uncompressed = sum(info.file_size for info in infos)
        total_compressed = sum(info.compress_size for info in infos)
        if total_uncompressed > limits.max_uncompressed_bytes:
            findings.append(
                warning(
                    "zip-uncompressed-limit",
                    f"archive declares {total_uncompressed} uncompressed bytes; "
                    f"limit is {limits.max_uncompressed_bytes}",
                )
            )
        if (
            total_compressed > 0
            and total_uncompressed > 1024 * 1024
            and total_uncompressed / total_compressed > 1000
        ):
            findings.append(
                warning(
                    "zip-compression-ratio",
                    f"compression ratio is {total_uncompressed / total_compressed:.0f}:1",
                )
            )

        entries: list[ContainerEntry] = []
        seen: set[str] = set()
        nested: list[dict[str, str]] = []
        remaining = limits.max_uncompressed_bytes
        for zip_info in infos:
            name = zip_info.filename
            flags = list(_path_flags(name))
            if name in seen:
                flags.append("duplicate-name")
            seen.add(name)
            if _is_symlink(zip_info):
                flags.append("symlink")
            if zip_info.flag_bits & 0x1:
                flags.append("encrypted")
            if zip_info.compress_type not in _SUPPORTED_METHODS:
                flags.append("unsupported-method")
            if any(flag in flags for flag in ("path-traversal", "absolute-path", "drive-path")):
                findings.append(
                    warning(
                        "zip-unsafe-path",
                        f"archive member has an unsafe path: {name!r}",
                    )
                )
            if "symlink" in flags:
                findings.append(warning("zip-symlink", f"archive member is a symlink: {name!r}"))
            if "duplicate-name" in flags:
                findings.append(
                    warning("zip-duplicate-name", f"duplicate archive member: {name!r}")
                )
            if "encrypted" in flags:
                findings.append(warning("zip-encrypted", f"archive member is encrypted: {name!r}"))
            if "unsupported-method" in flags:
                findings.append(
                    warning(
                        "zip-compression",
                        f"archive member uses unsupported compression: {name!r}",
                    )
                )

            digest: str | None = None
            crc_ok: bool | None = None
            header = b""
            if (
                not _is_directory(zip_info)
                and "encrypted" not in flags
                and zip_info.compress_type in _SUPPORTED_METHODS
                and remaining > 0
            ):
                try:
                    crc = 0
                    hasher = hashlib.sha256()
                    consumed = 0
                    with archive.open(zip_info) as handle:
                        while True:
                            chunk = handle.read(_READ_CHUNK)
                            if not chunk:
                                break
                            if consumed + len(chunk) > remaining:
                                chunk = chunk[: remaining - consumed]
                                flags.append("truncated")
                            if not chunk:
                                break
                            crc = zlib.crc32(chunk, crc)
                            hasher.update(chunk)
                            if len(header) < 512:
                                header += chunk[: 512 - len(header)]
                            consumed += len(chunk)
                            if "truncated" in flags:
                                break
                    remaining -= consumed
                    crc_ok = (crc & 0xFFFFFFFF) == zip_info.CRC
                    if crc_ok:
                        digest = hasher.hexdigest()
                    else:
                        flags.append("crc-mismatch")
                        findings.append(
                            error(
                                "zip-crc-mismatch",
                                f"archive member CRC does not match: {name!r}",
                            )
                        )
                except BadZipFile as exc:
                    if "CRC" in str(exc):
                        flags.append("crc-mismatch")
                        findings.append(
                            error(
                                "zip-crc-mismatch",
                                f"archive member CRC does not match: {name!r}",
                            )
                        )
                    else:
                        flags.append("unreadable")
                        findings.append(
                            warning(
                                "zip-unreadable",
                                f"cannot read archive member {name!r}: {exc}",
                            )
                        )
                except (OSError, RuntimeError, ValueError, zlib.error) as exc:
                    flags.append("unreadable")
                    findings.append(
                        warning(
                            "zip-unreadable",
                            f"cannot read archive member {name!r}: {exc}",
                        )
                    )
            if header:
                nested_format = magic_format(header)
                if nested_format in {"zip", "gzip", "tar", "pdf"}:
                    flags.append("nested-archive")
                    nested.append({"name": name, "format": nested_format})
            entries.append(
                ContainerEntry(
                    name=name,
                    size=zip_info.file_size,
                    compressed_size=zip_info.compress_size,
                    media_type=_media_type(name),
                    method=_COMPRESSION_NAMES.get(
                        zip_info.compress_type, f"method-{zip_info.compress_type}"
                    ),
                    crc32=zip_info.CRC,
                    sha256=digest,
                    encrypted="encrypted" in flags,
                    is_directory=_is_directory(zip_info),
                    flags=tuple(dict.fromkeys(flags)),
                )
            )
        metadata["read_uncompressed_bytes"] = limits.max_uncompressed_bytes - remaining
        metadata["nested_archives"] = nested
        if nested:
            findings.append(
                info(
                    "zip-nested-archive",
                    f"{len(nested)} nested archive member(s) found",
                )
            )
    return ZipInspection(entries=tuple(entries), findings=tuple(findings), metadata=metadata)


def zip_names(data: bytes) -> tuple[str, ...]:
    try:
        with _open_zip(data) as archive:
            return tuple(info.filename for info in archive.infolist())
    except (BadZipFile, OSError, ValueError):
        return ()


def read_member(
    data: bytes,
    name: str,
    limits: InspectionLimits,
    *,
    max_bytes: int | None = None,
) -> bytes | None:
    cap = min(max_bytes or limits.max_text_bytes, limits.max_uncompressed_bytes)
    try:
        with _open_zip(data) as archive:
            info = archive.getinfo(name)
            if info.file_size > cap:
                return None
            with archive.open(info) as handle:
                payload = handle.read(cap + 1)
    except (KeyError, BadZipFile, OSError, RuntimeError, ValueError, zlib.error):
        return None
    if len(payload) > cap:
        return None
    return payload


def safe_member_text(
    data: bytes,
    name: str,
    limits: InspectionLimits,
    *,
    max_bytes: int | None = None,
) -> str | None:
    payload = read_member(data, name, limits, max_bytes=max_bytes)
    if payload is None:
        return None
    return payload.decode("utf-8", "replace")
