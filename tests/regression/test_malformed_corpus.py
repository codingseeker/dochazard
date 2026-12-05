from __future__ import annotations

from dochazard.formats import validate_bytes
from dochazard.testing import fixture_for, mutate


def test_malformed_corpus_cases() -> None:
    cases = [
        ("png", "truncate", "png-truncated"),
        ("jpeg", "truncate", "jpeg-"),
        ("gif", "truncate", "gif-"),
        ("webp", "truncate", "webp-"),
        ("tiff", "truncate", "tiff-"),
        ("bmp", "truncate", "bmp-"),
        ("xml", "xml-entity", "xml-external-entity"),
        ("html", "html-script", "html-script"),
        ("svg", "svg-script", "svg-script"),
        ("markdown", "markdown-script", "markdown-active-url"),
        ("rtf", "rtf-active", "rtf-embedded-object"),
        ("docx", "zip-slip", "zip-unsafe-path"),
        ("pptx", "zip-slip", "zip-unsafe-path"),
        ("xlsx", "zip-slip", "zip-unsafe-path"),
        ("odt", "zip-slip", "zip-unsafe-path"),
        ("ods", "zip-duplicate", "zip-duplicate-name"),
        ("odp", "zip-slip", "zip-unsafe-path"),
        ("epub", "zip-slip", "zip-unsafe-path"),
        ("gzip", "gzip-corrupt-crc", "gzip-crc"),
        ("tar", "tar-traversal", "tar-path-traversal"),
    ]
    for format_id, mutation_id, expected_prefix in cases:
        payload = mutate(fixture_for(format_id, seed=0), mutation_id, format_id=format_id, seed=0)
        result = validate_bytes(payload, format_id=format_id)
        codes = {finding.code for finding in result.report.findings}
        assert any(code.startswith(expected_prefix) or expected_prefix in code for code in codes), (
            format_id,
            mutation_id,
            sorted(codes),
        )
