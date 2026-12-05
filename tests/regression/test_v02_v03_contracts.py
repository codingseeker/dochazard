from __future__ import annotations

import pytest

from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.modules.registry import get_registry
from dochazard.transforms.pipeline import apply_pipeline
from dochazard.transforms.registry import get_transformation_registry

EXPECTED_MODULE_IDS = (
    "PDF-ACTION-001",
    "PDF-ACTION-002",
    "PDF-ACTION-003",
    "PDF-ACTION-004",
    "PDF-ACTION-005",
    "PDF-ACTION-006",
    "PDF-ACTION-007",
    "PDF-ACTION-008",
    "PDF-ANNOTATION-001",
    "PDF-ANNOTATION-002",
    "PDF-ANNOTATION-003",
    "PDF-ANNOTATION-004",
    "PDF-ANNOTATION-005",
    "PDF-ANNOTATION-006",
    "PDF-EMBED-001",
    "PDF-EMBED-002",
    "PDF-EMBED-003",
    "PDF-EMBED-004",
    "PDF-EMBED-005",
    "PDF-EMBED-006",
    "PDF-FORM-001",
    "PDF-FORM-002",
    "PDF-FORM-003",
    "PDF-FORM-004",
    "PDF-FORM-005",
    "PDF-FORM-006",
    "PDF-JS-001",
    "PDF-JS-002",
    "PDF-JS-003",
    "PDF-JS-004",
    "PDF-JS-005",
    "PDF-JS-006",
    "PDF-JS-007",
    "PDF-JS-008",
    "PDF-METADATA-001",
    "PDF-METADATA-002",
    "PDF-METADATA-003",
    "PDF-METADATA-004",
    "PDF-METADATA-005",
    "PDF-METADATA-006",
)

EXPECTED_TRANSFORMATION_IDS = (
    "dictionary-order",
    "dictionary-order-reverse",
    "flate-compression",
    "identity",
    "malformed-dictionary",
    "malformed-metadata",
    "malformed-page-tree",
    "malformed-reference",
    "malformed-stream-length",
    "malformed-xref-offset",
    "name-encoding-hex",
    "object-order",
    "object-order-reverse",
    "remove-root",
    "renumber-objects",
    "string-encoding-hex",
    "string-encoding-literal",
    "truncate-document",
    "whitespace-pretty",
)

EXPECTED_INVALID_IDS = (
    "malformed-dictionary",
    "malformed-metadata",
    "malformed-page-tree",
    "malformed-reference",
    "malformed-stream-length",
    "malformed-xref-offset",
    "remove-root",
    "truncate-document",
)

EXPECTED_LEVEL_PIPELINES = {
    0: ("identity",),
    1: (
        "name-encoding-hex",
        "string-encoding-hex",
        "whitespace-pretty",
    ),
    2: (
        "renumber-objects",
        "dictionary-order",
        "name-encoding-hex",
        "string-encoding-hex",
        "whitespace-pretty",
        "object-order",
    ),
    3: (
        "renumber-objects",
        "flate-compression",
        "dictionary-order",
        "name-encoding-hex",
        "string-encoding-hex",
        "whitespace-pretty",
        "object-order",
    ),
    4: (
        "renumber-objects",
        "flate-compression",
        "dictionary-order",
        "name-encoding-hex",
        "string-encoding-hex",
        "whitespace-pretty",
        "object-order",
        "malformed-stream-length",
    ),
}


def test_module_ids_are_stable() -> None:
    ids = tuple(module.id for module in get_registry().all())
    assert ids == EXPECTED_MODULE_IDS


def test_transformation_ids_are_stable() -> None:
    ids = tuple(item.id for item in get_transformation_registry().all())
    assert ids == EXPECTED_TRANSFORMATION_IDS


@pytest.mark.parametrize("level", sorted(EXPECTED_LEVEL_PIPELINES))
def test_level_pipelines_are_stable(level: int) -> None:
    transformations = get_transformation_registry().pipeline_for_level(level)
    assert tuple(item.id for item in transformations) == EXPECTED_LEVEL_PIPELINES[level]


@pytest.mark.parametrize("transformation_id", EXPECTED_TRANSFORMATION_IDS)
def test_each_transformation_has_a_stable_classification(
    transformation_id: str,
) -> None:
    source = generate_minimal_pdf(DocumentSpec(seed=0))
    transformation = get_transformation_registry().get(transformation_id)
    result = apply_pipeline(source, (transformation,), seed=0)
    if transformation_id in EXPECTED_INVALID_IDS:
        assert result.validity_status == "verified-invalid"
        assert result.validation is not None
        assert result.validation.errors
    else:
        assert result.validity_status == "verified-valid"
        assert result.validation is not None
        assert result.validation.valid
