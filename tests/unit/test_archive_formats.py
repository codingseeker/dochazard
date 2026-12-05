from __future__ import annotations

import io
import tarfile
import zipfile

import format_factories as factories
import pytest

from dochazard.formats import inspect_bytes
from dochazard.formats.models import InspectionLimits
from dochazard.formats.ziputil import inspect_zip, read_member, safe_member_text, zip_names


def findings(payload: bytes, format_id: str | None = None) -> set[str]:
    return {finding.code for finding in inspect_bytes(payload, format_id=format_id).findings}


def test_gzip_metadata_and_checksums() -> None:
    report = inspect_bytes(factories.make_gzip(b"hello gzip payload"))
    assert report.format_id == "gzip"
    assert report.metadata["method"] == "deflate"
    assert report.metadata["decompressed_bytes"] == len(b"hello gzip payload")
    assert report.metadata["crc32_ok"] is True
    assert report.metadata["isize_ok"] is True
    assert report.valid


def test_gzip_truncation_is_reported() -> None:
    report = inspect_bytes(factories.make_gzip(b"hello", truncated=True))
    assert "gzip-truncated" in {finding.code for finding in report.findings}


def test_gzip_trailing_data_is_reported() -> None:
    report = inspect_bytes(factories.make_gzip(b"hello", garbage=b"junk"))
    assert report.metadata["trailing_bytes"] == 4
    assert "gzip-trailing-data" in {finding.code for finding in report.findings}


def test_gzip_crc_mismatch_is_an_error() -> None:
    payload = bytearray(factories.make_gzip(b"hello gzip payload"))
    payload[-8] ^= 0xFF
    report = inspect_bytes(bytes(payload), format_id="gzip")
    assert report.metadata["crc32_ok"] is False
    assert "gzip-crc" in {finding.code for finding in report.findings}
    assert not report.valid


def test_gzip_size_limit_stops_decompression() -> None:
    limits = InspectionLimits(max_uncompressed_bytes=4)
    report = inspect_bytes(factories.make_gzip(b"0123456789"), limits=limits)
    assert report.metadata["decompressed_bytes"] == 4
    assert "gzip-size-limit" in {finding.code for finding in report.findings}


def test_gzip_detects_nested_archives() -> None:
    nested_tar = factories.make_tar([("file.txt", b"payload")])
    report = inspect_bytes(factories.make_gzip(nested_tar))
    assert report.metadata["nested_format"] == "tar"
    assert report.metadata["max_nesting"] == 4
    assert "gzip-nested-archive" in {finding.code for finding in report.findings}


def test_tar_entries_and_metadata() -> None:
    payload = factories.make_tar(
        [("file.txt", b"hello"), ("dir/", b""), ("dir/second.txt", b"data")]
    )
    report = inspect_bytes(payload)
    assert report.format_id == "tar"
    assert report.metadata["entry_count"] == 3
    assert report.metadata["format"] == "ustar"
    assert report.metadata["payload_bytes"] == len("hello") + len("data")
    assert report.valid
    names = [entry.name for entry in report.entries]
    assert "file.txt" in names
    assert "dir/second.txt" in names
    types = report.structure["types"]
    assert types["regular"] == 2
    assert types["directory"] == 1


def test_tar_missing_end_marker_is_reported() -> None:
    payload = factories.make_tar([("file.txt", b"hello")], trailing_zero=False)
    report = inspect_bytes(payload, format_id="tar")
    assert "tar-end" in {finding.code for finding in report.findings}


def test_tar_traversal_and_absolute_paths_are_reported() -> None:
    payload = factories.make_tar([("../../etc/passwd", b"x")])
    codes = findings(payload, format_id="tar")
    assert "tar-path-traversal" in codes
    absolute = factories.make_tar([("/tmp/evil", b"x")])
    assert "tar-absolute-path" in findings(absolute, format_id="tar")


def test_tar_symlink_hardlink_and_special_files() -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        link = tarfile.TarInfo("symlink")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        archive.addfile(link)
        hard = tarfile.TarInfo("hardlink")
        hard.type = tarfile.LNKTYPE
        hard.linkname = "symlink"
        archive.addfile(hard)
    report = inspect_bytes(buffer.getvalue(), format_id="tar")
    codes = {finding.code for finding in report.findings}
    assert {"tar-symlink", "tar-hardlink"} <= codes
    assert "link" in report.entries[0].flags


def test_tar_nested_archive_is_flagged() -> None:
    nested = factories.make_gzip(b"payload")
    report = inspect_bytes(factories.make_tar([("bundle.tar.gz", nested)]))
    assert report.metadata["nested_archives"] == [{"name": "bundle.tar.gz", "format": "gzip"}]
    assert "tar-nested-archive" in {finding.code for finding in report.findings}


def test_tar_entry_limit() -> None:
    payload = factories.make_tar([("a", b"1"), ("b", b"2"), ("c", b"3")])
    report = inspect_bytes(payload, limits=InspectionLimits(max_entries=2))
    assert "tar-entry-limit" in {finding.code for finding in report.findings}


def test_tar_checksum_failure_is_an_error() -> None:
    payload = bytearray(factories.make_tar([("file.txt", b"hello")]))
    payload[148] ^= 0xFF
    report = inspect_bytes(bytes(payload), format_id="tar")
    assert "tar-checksum" in {finding.code for finding in report.findings}
    assert not report.valid


def test_zip_entries_and_metadata() -> None:
    payload = factories.zip_bytes({"a.txt": "alpha", "dir/b.bin": b"\x00\x01"})
    inspection = inspect_zip(payload, InspectionLimits())
    assert len(inspection.entries) == 2
    assert inspection.metadata["entry_count"] == 2
    assert inspection.metadata["declared_uncompressed_bytes"] == 7
    names = [entry.name for entry in inspection.entries]
    assert names == ["a.txt", "dir/b.bin"]
    text_entry = inspection.entries[0]
    assert text_entry.media_type == "text/plain"
    assert text_entry.sha256
    assert text_entry.crc32 is not None


def test_zip_names_and_member_readers() -> None:
    payload = factories.zip_bytes({"a.txt": "alpha", "nested/b.txt": "beta"})
    assert zip_names(payload) == ("a.txt", "nested/b.txt")
    limits = InspectionLimits()
    assert read_member(payload, "a.txt", limits) == b"alpha"
    assert safe_member_text(payload, "nested/b.txt", limits) == "beta"
    assert read_member(payload, "missing", limits) is None
    assert safe_member_text(payload, "a.txt", limits, max_bytes=2) is None


def test_zip_unsafe_paths_are_reported() -> None:
    payload = factories.zip_bytes({"../evil.txt": "x", "/absolute.txt": "y"})
    inspection = inspect_zip(payload, InspectionLimits())
    codes = {finding.code for finding in inspection.findings}
    assert "zip-unsafe-path" in codes
    flags = {entry.name: entry.flags for entry in inspection.entries}
    assert "path-traversal" in flags["../evil.txt"]
    assert "absolute-path" in flags["/absolute.txt"]


def test_zip_duplicate_names_are_reported() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("same.txt", "one")
        archive.writestr("same.txt", "two")
    inspection = inspect_zip(buffer.getvalue(), InspectionLimits())
    assert "zip-duplicate-name" in {finding.code for finding in inspection.findings}


def test_zip_symlink_is_reported() -> None:
    buffer = io.BytesIO()
    info = zipfile.ZipInfo("link")
    info.external_attr = 0o120777 << 16
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(info, "/etc/passwd")
    inspection = inspect_zip(buffer.getvalue(), InspectionLimits())
    assert "zip-symlink" in {finding.code for finding in inspection.findings}


def test_zip_crc_mismatch_is_an_error() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("data.txt", "hello")
    payload = buffer.getvalue().replace(b"hello", b"jello", 1)
    inspection = inspect_zip(payload, InspectionLimits())
    assert "zip-crc-mismatch" in {finding.code for finding in inspection.findings}
    assert any(finding.is_error for finding in inspection.findings)


def test_zip_entry_and_size_limits() -> None:
    payload = factories.zip_bytes({"a.txt": "alpha", "b.txt": "beta"})
    entries = inspect_zip(payload, InspectionLimits(max_entries=1))
    assert "zip-entry-limit" in {finding.code for finding in entries.findings}
    assert len(entries.entries) == 1
    size = inspect_zip(payload, InspectionLimits(max_uncompressed_bytes=1))
    assert "zip-uncompressed-limit" in {finding.code for finding in size.findings}


def test_zip_nested_archive_members_are_flagged() -> None:
    payload = factories.zip_bytes(
        {"inner.gz": factories.make_gzip(b"payload"), "plain.txt": "text"}
    )
    inspection = inspect_zip(payload, InspectionLimits())
    assert inspection.metadata["nested_archives"] == [{"name": "inner.gz", "format": "gzip"}]
    assert "zip-nested-archive" in {finding.code for finding in inspection.findings}


def test_non_zip_payload_is_handled() -> None:
    inspection = inspect_zip(b"not a zip", InspectionLimits())
    assert inspection.entries == ()
    assert "zip-open" in {finding.code for finding in inspection.findings}


def test_archive_reports_include_container_entries() -> None:
    for payload in (
        factories.make_gzip(b"payload"),
        factories.make_tar([("file.txt", b"payload")]),
    ):
        report = inspect_bytes(payload)
        assert report.sha256
        if report.format_id == "tar":
            assert report.entries
        else:
            assert report.metadata["decompressed_bytes"] == len(b"payload")


def test_archive_limits_are_validated() -> None:
    with pytest.raises(ValueError):
        InspectionLimits(max_uncompressed_bytes=0)
    with pytest.raises(ValueError):
        InspectionLimits(max_nesting=0)
