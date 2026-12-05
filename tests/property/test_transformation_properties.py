from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from dochazard.core.loader import load_pdf
from dochazard.core.serializer import SerializationOptions
from dochazard.core.validation import validate_pdf_bytes
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.transforms.pipeline import apply_pipeline
from dochazard.transforms.registry import get_transformation_registry

pytestmark = pytest.mark.property


@given(st.integers(min_value=0, max_value=2**32), st.sampled_from([0, 1, 2, 3]))
@settings(max_examples=30)
def test_safe_levels_are_always_valid(seed: int, level: int) -> None:
    source = generate_minimal_pdf(DocumentSpec(seed=seed))
    registry = get_transformation_registry()
    result = apply_pipeline(source, registry.pipeline_for_level(level), seed=seed)
    assert result.validity_status == "verified-valid"
    assert validate_pdf_bytes(result.data).valid


@given(st.integers(min_value=0, max_value=2**32), st.sampled_from([1, 2, 3, 4]))
@settings(max_examples=30)
def test_pipeline_output_is_deterministic(seed: int, level: int) -> None:
    source = generate_minimal_pdf(DocumentSpec(seed=seed))
    registry = get_transformation_registry()
    transformations = registry.pipeline_for_level(level)
    first = apply_pipeline(source, transformations, seed=seed)
    second = apply_pipeline(source, transformations, seed=seed)
    assert first.data == second.data


@given(st.binary(max_size=200))
@settings(max_examples=50)
def test_name_encoding_roundtrip(data: bytes) -> None:
    from dochazard.core.objects import PdfName
    from dochazard.core.parser import Parser
    from dochazard.core.serializer import serialize_object

    encoded = serialize_object(
        PdfName(data),
        SerializationOptions(name_encoding="hex"),
    )
    parsed = Parser(encoded).parse_object()
    assert isinstance(parsed, PdfName)
    assert parsed.value == data


@given(st.binary(max_size=200))
@settings(max_examples=50)
def test_string_encoding_roundtrip(data: bytes) -> None:
    from dochazard.core.objects import PdfString
    from dochazard.core.parser import Parser
    from dochazard.core.serializer import serialize_object

    for encoding in ("literal", "hex"):
        encoded = serialize_object(
            PdfString(data),
            SerializationOptions(string_encoding=encoding),
        )
        parsed = Parser(encoded).parse_object()
        assert isinstance(parsed, PdfString)
        assert parsed.data == data


@given(st.integers(min_value=0, max_value=2**32))
@settings(max_examples=20)
def test_safe_pipeline_preserves_semantics(seed: int) -> None:
    source = generate_minimal_pdf(DocumentSpec(seed=seed))
    registry = get_transformation_registry()
    result = apply_pipeline(
        source,
        (registry.get("name-encoding-hex"), registry.get("string-encoding-hex")),
        seed=seed,
    )
    options = SerializationOptions(
        dictionary_order="sorted",
        string_encoding="literal",
        spacing="pretty",
    )
    original = load_pdf(source).to_document().to_bytes(options=options)
    transformed = load_pdf(result.data).to_document().to_bytes(options=options)
    assert transformed == original
