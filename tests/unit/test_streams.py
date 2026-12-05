"""Tests for stream construction helpers."""

from __future__ import annotations

import pytest

from dochazard.core.parser import Parser
from dochazard.core.serializer import serialize_object
from dochazard.core.streams import stream_from_bytes, text_content_stream


def test_stream_from_bytes() -> None:
    stream = stream_from_bytes(b"data", entries={"Type": "Example"})
    assert stream.data == b"data"
    assert stream.dictionary.get("Length").value == 4


def test_text_content_stream_escapes_strings() -> None:
    stream = text_content_stream(["a (b)", "c\\d"])
    assert b"(a \\(b\\)) Tj" in stream.data
    assert b"(c\\\\d) Tj" in stream.data
    assert stream.data.startswith(b"BT\n")
    assert stream.data.endswith(b"ET\n")


def test_text_content_stream_rejects_bad_font_size() -> None:
    with pytest.raises(ValueError):
        text_content_stream(["x"], font_size=0)


def test_stream_roundtrip() -> None:
    stream = text_content_stream(["hello"])
    encoded = serialize_object(stream)
    parsed = Parser(b"1 0 obj\n" + encoded + b"\nendobj\n").parse_indirect_object()
    assert parsed.value.data == stream.data
