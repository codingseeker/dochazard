from __future__ import annotations

import struct

import pytest

from dochazard.formats import inspect_bytes
from tests.unit import format_factories as factories


def codes(payload: bytes) -> set[str]:
    return {finding.code for finding in inspect_bytes(payload).findings}


def test_png_metadata_and_chunks() -> None:
    report = inspect_bytes(factories.make_png(width=5, height=7, text=True))
    assert report.format_id == "png"
    assert report.metadata["width"] == 5
    assert report.metadata["height"] == 7
    assert report.metadata["bit_depth"] == 8
    assert report.metadata["colour_type"] == 2
    assert report.metadata["text_chunks"] == [{"keyword": "Author", "text": "DocHazard"}]
    chunk_types = [chunk["type"] for chunk in report.structure["chunks"]]
    assert chunk_types[0] == "IHDR"
    assert chunk_types[-1] == "IEND"
    assert report.valid


def test_png_crc_mismatch_is_reported() -> None:
    findings = codes(factories.make_png(corrupt_crc=True))
    assert "png-crc-mismatch" in findings


def test_png_truncation_and_zero_dimensions() -> None:
    assert "png-missing-iend" in codes(factories.make_png(truncated=True))
    zero = factories.make_png(width=0, height=0)
    assert "png-zero-dimension" in codes(zero)


def test_png_trailing_data_is_reported() -> None:
    findings = codes(factories.make_png(trailing=b"junk"))
    assert "png-trailing-data" in findings


def test_png_chunk_limit() -> None:
    from dochazard.formats.models import InspectionLimits

    report = inspect_bytes(factories.make_png(), limits=InspectionLimits(max_entries=1))
    assert "png-chunk-limit" in {finding.code for finding in report.findings}


def test_jpeg_metadata_segments() -> None:
    report = inspect_bytes(factories.make_jpeg(width=10, height=6, comment=True, exif=True))
    assert report.format_id == "jpeg"
    assert report.metadata["width"] == 10
    assert report.metadata["height"] == 6
    assert report.metadata["components"] == 1
    assert report.metadata["jfif"]["version"] == "1.02"
    assert report.metadata["comments"] == ["DocHazard JPEG"]
    assert report.metadata["exif_bytes"] > 0
    assert report.valid


def test_jpeg_truncation_is_reported() -> None:
    findings = codes(factories.make_jpeg(truncated=True))
    assert "jpeg-missing-eoi" in findings


def test_jpeg_trailing_data_is_reported() -> None:
    assert "jpeg-trailing-data" in codes(factories.make_jpeg(trailing=b"\x00\x00"))


def test_gif_metadata_and_blocks() -> None:
    report = inspect_bytes(
        factories.make_gif(width=3, height=4, comment="hello", application=True)
    )
    assert report.format_id == "gif"
    assert report.metadata["version"] == "GIF89a"
    assert report.metadata["width"] == 3
    assert report.metadata["height"] == 4
    assert report.metadata["global_colour_table"]
    assert report.metadata["frames"] == 1
    assert report.metadata["comments"] == ["hello"]
    assert "NETSCAPE2.0" in report.metadata["application_ids"]
    assert report.valid


def test_gif_truncation_is_reported() -> None:
    findings = codes(factories.make_gif(truncated=True))
    assert "gif-no-frames" in findings or "gif-truncated-image-data" in findings


def test_webp_lossless_metadata() -> None:
    report = inspect_bytes(factories.make_webp(width=8, height=4, features=True))
    assert report.format_id == "webp"
    assert report.metadata["width"] == 8
    assert report.metadata["height"] == 4
    assert report.metadata["features"]["alpha"] is True
    assert report.valid


def test_webp_lossy_metadata_and_truncation() -> None:
    report = inspect_bytes(factories.make_webp(width=6, height=3, lossless=False))
    assert report.metadata["width"] == 6
    assert report.metadata["height"] == 3
    findings = codes(factories.make_webp(truncated=True))
    assert "webp-truncated-chunk" in findings or "webp-truncated" in findings


def test_tiff_metadata_and_entries() -> None:
    report = inspect_bytes(factories.make_tiff(width=12, height=9, make="DocHazard"))
    assert report.format_id == "tiff"
    assert report.metadata["byte_order"] == "little"
    assert report.metadata["width"] == 12
    assert report.metadata["height"] == 9
    assert report.metadata["make"] == "DocHazard"
    assert report.metadata["compression_name"] == "none"
    assert report.metadata["ifd_count"] == 1
    assert report.structure["tags"]["image_width"] == 12
    assert report.valid


def test_tiff_big_endian_and_bigtiff() -> None:
    report = inspect_bytes(factories.make_tiff(big_endian=True))
    assert report.metadata["byte_order"] == "big"
    bigtiff = inspect_bytes(factories.make_tiff(bad_magic=True))
    assert "tiff-bigtiff" in {finding.code for finding in bigtiff.findings}


def test_bmp_metadata_and_compression() -> None:
    report = inspect_bytes(factories.make_bmp(width=7, height=5, bits=32))
    assert report.format_id == "bmp"
    assert report.metadata["width"] == 7
    assert report.metadata["height"] == 5
    assert report.metadata["bits_per_pixel"] == 32
    assert report.metadata["compression_name"] == "rgb"
    assert report.valid


def test_bmp_size_mismatch_and_embedded_image() -> None:
    mismatch = codes(factories.make_bmp(declared_size=1))
    assert "bmp-size-mismatch" in mismatch
    embedded = codes(factories.make_bmp(compression=4))
    assert "bmp-embedded-image" in embedded


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (factories.make_png(), "png"),
        (factories.make_jpeg(), "jpeg"),
        (factories.make_gif(), "gif"),
        (factories.make_webp(), "webp"),
        (factories.make_tiff(), "tiff"),
        (factories.make_bmp(), "bmp"),
    ],
)
def test_image_detection(payload: bytes, expected: str) -> None:
    assert inspect_bytes(payload).format_id == expected


def test_image_reports_are_deterministic() -> None:
    payload = factories.make_png(text=True)
    first = inspect_bytes(payload)
    second = inspect_bytes(payload)
    assert first.to_dict() == second.to_dict()
    assert len(first.sha256) == 64


def test_invalid_png_signature() -> None:
    report = inspect_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 4, format_id="png")
    assert not report.detected
    assert any(finding.code.startswith("png-") for finding in report.findings)


def test_png_invalid_crc_value() -> None:
    payload = b"\x89PNG\r\n\x1a\n" + factories.png_chunk(b"IHDR", b"\x00" * 13, crc=1)
    codes_found = {finding.code for finding in inspect_bytes(payload, format_id="png").findings}
    assert "png-crc-mismatch" in codes_found
    assert "png-missing-iend" in codes_found


def test_jpeg_comment_and_frame_offsets() -> None:
    report = inspect_bytes(factories.make_jpeg())
    markers = [marker["marker"] for marker in report.structure["markers"]]
    assert "FFD8" in markers
    assert "FFC0" in markers
    assert "FFDA" in markers
    assert "FFD9" in markers
