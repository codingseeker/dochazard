from __future__ import annotations

import random
import zlib

import pytest

from dochazard.core.loader import PdfLoadError, load_pdf
from dochazard.core.objects import PdfName, PdfStream
from dochazard.core.validation import validate_pdf_bytes
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.transforms.base import TransformationManifest
from dochazard.transforms.pipeline import apply_pipeline, expected_validity
from dochazard.transforms.registry import (
    TransformationSelectionError,
    get_transformation_registry,
)

VALID_TRANSFORMATIONS = {
    "dictionary-order",
    "dictionary-order-reverse",
    "flate-compression",
    "identity",
    "name-encoding-hex",
    "object-order",
    "object-order-reverse",
    "renumber-objects",
    "string-encoding-hex",
    "string-encoding-literal",
    "whitespace-pretty",
}

INVALID_TRANSFORMATIONS = {
    "malformed-dictionary",
    "malformed-metadata",
    "malformed-page-tree",
    "malformed-reference",
    "malformed-stream-length",
    "malformed-xref-offset",
    "remove-root",
    "truncate-document",
}


@pytest.fixture(scope="module")
def source_pdf() -> bytes:
    return generate_minimal_pdf(DocumentSpec(seed=13, title="Transform Fixture", text="Body"))


@pytest.fixture(scope="module")
def registry():
    return get_transformation_registry()


def test_registry_contains_expected_transformations(registry) -> None:
    ids = {transformation.id for transformation in registry.all()}
    assert ids == VALID_TRANSFORMATIONS | INVALID_TRANSFORMATIONS
    assert len(registry.all()) == 19


def test_transformation_manifests_are_complete(registry) -> None:
    for transformation in registry.all():
        manifest = transformation.manifest
        assert manifest.id == transformation.id
        assert manifest.name.strip()
        assert manifest.description.strip()
        assert manifest.input_requirements.strip()
        assert manifest.output_guarantees.strip()
        assert manifest.validation_requirements.strip()
        assert 0 <= manifest.level <= 4
        assert manifest.phase in {"document", "bytes"}
        assert manifest.validity_expected in {"valid", "invalid", "input-dependent"}
        payload = manifest.to_dict()
        assert payload["id"] == manifest.id
        assert payload["level"] == manifest.level


def test_manifest_validation_rejects_invalid_values() -> None:
    with pytest.raises(ValueError):
        TransformationManifest(
            id="Bad ID",
            name="x",
            description="x",
            level=1,
            phase="document",
            input_requirements="x",
            output_guarantees="x",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="x",
        )
    with pytest.raises(ValueError):
        TransformationManifest(
            id="valid-id",
            name="",
            description="x",
            level=1,
            phase="document",
            input_requirements="x",
            output_guarantees="x",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="x",
        )
    with pytest.raises(ValueError):
        TransformationManifest(
            id="valid-id",
            name="x",
            description="x",
            level=5,
            phase="document",
            input_requirements="x",
            output_guarantees="x",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="x",
        )


@pytest.mark.parametrize("transformation_id", sorted(VALID_TRANSFORMATIONS))
def test_valid_transformations_are_verified_valid(
    registry,
    source_pdf: bytes,
    transformation_id: str,
) -> None:
    transformation = registry.get(transformation_id)
    result = apply_pipeline(source_pdf, (transformation,), seed=5)
    assert result.validity_status == "verified-valid"
    assert result.expected_validity in {"valid", "input-dependent"}
    assert result.validation is not None
    assert result.validation.valid
    assert validate_pdf_bytes(result.data).valid
    loaded = load_pdf(result.data)
    assert len(loaded.objects) == 6


@pytest.mark.parametrize("transformation_id", sorted(INVALID_TRANSFORMATIONS))
def test_invalid_transformations_are_verified_invalid(
    registry,
    source_pdf: bytes,
    transformation_id: str,
) -> None:
    transformation = registry.get(transformation_id)
    result = apply_pipeline(source_pdf, (transformation,), seed=5)
    assert result.expected_validity == "invalid"
    assert result.validity_status == "verified-invalid"
    assert result.validation is not None
    assert result.validation.valid is False


@pytest.mark.parametrize(
    "transformation_id", sorted(VALID_TRANSFORMATIONS | INVALID_TRANSFORMATIONS)
)
def test_transformations_are_reproducible(
    registry,
    source_pdf: bytes,
    transformation_id: str,
) -> None:
    transformation = registry.get(transformation_id)
    first = apply_pipeline(source_pdf, (transformation,), seed=31)
    second = apply_pipeline(source_pdf, (transformation,), seed=31)
    assert first.data == second.data
    assert first.output_sha256 == second.output_sha256


def test_seeded_structural_transformations_change_with_seed(
    registry,
    source_pdf: bytes,
) -> None:
    for transformation_id in ("object-order", "renumber-objects"):
        transformation = registry.get(transformation_id)
        first = apply_pipeline(source_pdf, (transformation,), seed=1)
        second = apply_pipeline(source_pdf, (transformation,), seed=2)
        assert first.data != second.data


def test_seed_independent_transformations_do_not_change_with_seed(
    registry,
    source_pdf: bytes,
) -> None:
    for transformation_id in (
        "identity",
        "dictionary-order",
        "name-encoding-hex",
        "string-encoding-hex",
        "string-encoding-literal",
        "whitespace-pretty",
        "flate-compression",
    ):
        transformation = registry.get(transformation_id)
        first = apply_pipeline(source_pdf, (transformation,), seed=1)
        second = apply_pipeline(source_pdf, (transformation,), seed=2)
        assert first.data == second.data


@pytest.mark.parametrize("level", [0, 1, 2, 3])
def test_safe_pipeline_levels_are_valid(registry, source_pdf: bytes, level: int) -> None:
    transformations = registry.pipeline_for_level(level)
    result = apply_pipeline(source_pdf, transformations, seed=9)
    assert result.validity_status == "verified-valid"
    assert result.validation is not None and result.validation.valid
    assert result.semantic_equivalence_expected is True


def test_malformed_pipeline_level_is_invalid(registry, source_pdf: bytes) -> None:
    transformations = registry.pipeline_for_level(4)
    result = apply_pipeline(source_pdf, transformations, seed=9)
    assert result.expected_validity == "invalid"
    assert result.validity_status == "verified-invalid"
    assert result.semantic_equivalence_expected is False
    assert result.validation is not None and not result.validation.valid


@pytest.mark.parametrize("level", [2, 3, 4])
def test_seeded_levels_change_with_seed(
    registry,
    source_pdf: bytes,
    level: int,
) -> None:
    transformations = registry.pipeline_for_level(level)
    first = apply_pipeline(source_pdf, transformations, seed=1)
    second = apply_pipeline(source_pdf, transformations, seed=2)
    assert first.data != second.data


def test_validation_can_be_skipped(registry, source_pdf: bytes) -> None:
    result = apply_pipeline(
        source_pdf,
        registry.pipeline_for_level(1),
        seed=0,
        validate=False,
    )
    assert result.validation is None
    assert result.validity_status == "validation-skipped"
    assert result.success is False


def test_expected_validity_combinations(registry) -> None:
    identity = registry.get("identity")
    valid = registry.get("name-encoding-hex")
    invalid = registry.get("malformed-reference")
    assert expected_validity((identity,)) == "input-dependent"
    assert expected_validity((identity, valid)) == "input-dependent"
    assert expected_validity((valid,)) == "valid"
    assert expected_validity((valid, invalid)) == "invalid"
    assert expected_validity(()) == "input-dependent"


def test_name_encoding_is_hexadecimal(registry, source_pdf: bytes) -> None:
    transformation = registry.get("name-encoding-hex")
    data = apply_pipeline(source_pdf, (transformation,), seed=0).data
    assert b"/#54#79#70#65" in data
    loaded = load_pdf(data)
    assert loaded.version == "1.7"


def test_string_encoding_variants(registry, source_pdf: bytes) -> None:
    hex_data = apply_pipeline(
        source_pdf,
        (registry.get("string-encoding-hex"),),
        seed=0,
    ).data
    literal_data = apply_pipeline(
        source_pdf,
        (registry.get("string-encoding-literal"),),
        seed=0,
    ).data
    assert b"/Title <" in hex_data
    assert b"/Title (" in literal_data
    assert hex_data != literal_data


def test_whitespace_pretty_adds_formatting(registry, source_pdf: bytes) -> None:
    data = apply_pipeline(
        source_pdf,
        (registry.get("whitespace-pretty"),),
        seed=0,
    ).data
    assert b"<<\n  /" in data
    assert data != source_pdf


def test_dictionary_order_variants(registry, source_pdf: bytes) -> None:
    sorted_data = apply_pipeline(
        source_pdf,
        (registry.get("dictionary-order"),),
        seed=0,
    ).data
    reversed_data = apply_pipeline(
        source_pdf,
        (registry.get("dictionary-order-reverse"),),
        seed=0,
    ).data
    assert sorted_data != reversed_data
    assert validate_pdf_bytes(sorted_data).valid
    assert validate_pdf_bytes(reversed_data).valid


def test_object_order_reverse(registry, source_pdf: bytes) -> None:
    data = apply_pipeline(
        source_pdf,
        (registry.get("object-order-reverse"),),
        seed=0,
    ).data
    assert data.find(b"6 0 obj") < data.find(b"1 0 obj")


def test_object_order_uses_seeded_shuffle(registry, source_pdf: bytes) -> None:
    data = apply_pipeline(
        source_pdf,
        (registry.get("object-order"),),
        seed=0,
    ).data
    expected = sorted(range(1, 7))
    random.Random(0).shuffle(expected)
    positions = [data.find(f"{number} 0 obj".encode()) for number in expected]
    assert positions == sorted(positions)


def test_renumbering_preserves_loadability(registry, source_pdf: bytes) -> None:
    data = apply_pipeline(
        source_pdf,
        (registry.get("renumber-objects"),),
        seed=4,
    ).data
    loaded = load_pdf(data)
    assert set(loaded.objects) == set(range(1, 7))
    assert loaded.root.object_number in loaded.objects
    assert validate_pdf_bytes(data).valid


def test_flate_compression_roundtrip(registry, source_pdf: bytes) -> None:
    data = apply_pipeline(
        source_pdf,
        (registry.get("flate-compression"),),
        seed=0,
    ).data
    loaded = load_pdf(data)
    streams = [obj.value for obj in loaded.objects.values() if isinstance(obj.value, PdfStream)]
    assert streams
    for stream in streams:
        filter_value = stream.dictionary.get("Filter")
        assert isinstance(filter_value, PdfName)
        assert filter_value.value == b"FlateDecode"
        assert zlib.decompress(stream.data)


def test_identity_roundtrips_document(registry, source_pdf: bytes) -> None:
    result = apply_pipeline(source_pdf, (registry.get("identity"),), seed=0)
    assert result.validity_status == "verified-valid"
    loaded = load_pdf(result.data)
    assert loaded.root == load_pdf(source_pdf).root


def test_pipeline_rejects_negative_seed(registry, source_pdf: bytes) -> None:
    with pytest.raises(ValueError):
        apply_pipeline(
            source_pdf,
            registry.pipeline_for_level(0),
            seed=-1,
        )


def test_pipeline_requires_loadable_input(registry) -> None:
    with pytest.raises(PdfLoadError):
        apply_pipeline(b"not a pdf", registry.pipeline_for_level(1), seed=0)


def test_registry_selection_rules(registry) -> None:
    assert registry.select(["identity"])[0].id == "identity"
    assert [item.id for item in registry.select(level=0)] == ["identity"]
    with pytest.raises(TransformationSelectionError):
        registry.select(["identity"], level=1)
    with pytest.raises(TransformationSelectionError):
        registry.get("missing-transformation")
    with pytest.raises(TransformationSelectionError):
        registry.pipeline_for_level(5)
    with pytest.raises(TransformationSelectionError):
        registry.at_level(5)


def test_at_level_includes_lower_levels(registry) -> None:
    level_two = registry.at_level(2)
    assert {item.id for item in level_two} >= {
        "identity",
        "name-encoding-hex",
        "dictionary-order",
        "renumber-objects",
    }
    assert all(item.manifest.level <= 2 for item in level_two)
