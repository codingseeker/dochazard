from __future__ import annotations

import pytest

from dochazard.formats import (
    FormatInspectionError,
    FormatRegistry,
    InspectionBudget,
    InspectionLimits,
    InspectionTimeout,
    detect_format,
    format_infos,
    validate_bytes,
)
from dochazard.formats.images import PngAdapter
from dochazard.testing import (
    FORMAT_TRANSFORMS,
    MUTATIONS,
    SAFE_FIXTURES,
    apply_format_transform,
    fixture_for,
    fixture_ids,
    get_format_test_registry,
    mutate,
    mutation_ids,
    select_format_tests,
    transform_ids,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_safe_fixture_for_every_registered_adapter() -> None:
    registered = {info.format_id for info in format_infos()}
    assert set(fixture_ids()) == registered
    for format_id in fixture_ids():
        payload = fixture_for(format_id, seed=7)
        detection = detect_format(payload)
        assert detection is not None
        assert detection.format_id == format_id
        validation = validate_bytes(payload)
        assert validation.format_id == format_id
        assert validation.structural.detected
        assert validation.valid


def test_fixtures_are_deterministic() -> None:
    for format_id in fixture_ids():
        assert fixture_for(format_id, seed=5) == fixture_for(format_id, seed=5)
    assert fixture_for("png", seed=1) != fixture_for("png", seed=2)
    assert fixture_for("txt", seed=1) != fixture_for("txt", seed=2)


def test_format_test_manifests_are_complete_and_pass() -> None:
    registry = get_format_test_registry()
    tests = registry.all()
    assert len(tests) >= len(SAFE_FIXTURES)
    assert {test.manifest.format_id for test in tests} == set(fixture_ids())
    assert len({test.id for test in tests}) == len(tests)
    for test in tests:
        outcome = test.evaluate()
        assert outcome.passed, (test.id, outcome.failed_checks)
        assert outcome.validation.format_id == test.manifest.format_id


def test_format_test_selection_modes() -> None:
    registry = get_format_test_registry()
    selected = registry.select(format_ids=["png"])
    assert selected
    assert all(test.manifest.format_id == "png" for test in selected)
    assert registry.select(all_tests=True)
    assert select_format_tests(all_tests=True)
    with pytest.raises(ValueError):
        registry.select(test_ids=["FMT-PNG-001"], all_tests=True)
    with pytest.raises(KeyError):
        registry.get("FMT-MISSING-999")


def test_mutations_are_deterministic_and_observable() -> None:
    assert mutation_ids()
    for mutation in MUTATIONS:
        format_id = next(
            (item for item in fixture_ids() if mutation.supports(item)),
            None,
        )
        if format_id is None:
            continue
        source = fixture_for(format_id)
        first = mutate(source, mutation.mutation_id, format_id=format_id, seed=3)
        second = mutate(source, mutation.mutation_id, format_id=format_id, seed=3)
        assert first == second
    for format_id, mutation_id, expected in (
        ("html", "html-script", "html-script"),
        ("xml", "xml-entity", "xml-external-entity"),
        ("docx", "zip-slip", "zip-unsafe-path"),
        ("gzip", "gzip-corrupt-crc", "gzip-crc"),
        ("tar", "tar-traversal", "tar-path-traversal"),
    ):
        mutated = mutate(fixture_for(format_id), mutation_id, format_id=format_id)
        validation = validate_bytes(mutated, format_id=format_id)
        assert expected in {finding.code for finding in validation.report.findings}
    with pytest.raises(ValueError):
        mutate(b"x", "missing-mutation")
    with pytest.raises(ValueError):
        mutate(b"x", "html-script", format_id="png")


def test_format_transforms_preserve_detection_and_validity() -> None:
    assert transform_ids()
    for transform in FORMAT_TRANSFORMS:
        source = fixture_for(transform.format_id)
        first = apply_format_transform(
            source, transform.transform_id, format_id=transform.format_id, seed=4
        )
        second = apply_format_transform(
            source, transform.transform_id, format_id=transform.format_id, seed=4
        )
        assert first == second
        detection = detect_format(first)
        assert detection is not None
        assert detection.format_id == transform.format_id
        validation = validate_bytes(first, format_id=transform.format_id)
        assert validation.structural.valid, (
            transform.format_id,
            transform.transform_id,
            [finding.code for finding in validation.report.findings],
        )


def test_inspection_budget_and_registry_timeout() -> None:
    clock = FakeClock()
    budget = InspectionBudget(1.0, clock=clock)
    assert not budget.expired
    clock.now = 1.5
    assert budget.expired
    with pytest.raises(InspectionTimeout):
        budget.check()

    class SlowPngAdapter(PngAdapter):
        def inspect(self, data: bytes, *, limits: InspectionLimits | None = None):
            clock.now += 2.0
            return super().inspect(data, limits=limits)

    registry = FormatRegistry(clock=clock)
    registry.register(SlowPngAdapter())
    clock.now = 0.0
    with pytest.raises(InspectionTimeout):
        registry.inspect(fixture_for("png"), limits=InspectionLimits(max_seconds=1.0))


def test_resource_limits_bound_inspection() -> None:
    with pytest.raises(ValueError):
        InspectionLimits(max_bytes=0)
    with pytest.raises(FormatInspectionError):
        validate_bytes(b"x" * 64, format_id="txt", limits=InspectionLimits(max_bytes=8))


def test_structural_validity_is_separate_from_security_behavior() -> None:
    payload = mutate(fixture_for("html"), "html-script", format_id="html", seed=1)
    result = validate_bytes(payload, format_id="html")
    assert result.structural.valid
    assert result.security.active_content
    assert result.security.external_references
    assert result.security.risk_level == "high"
    assert "html-script" in result.security.codes


def test_polyglot_and_embedded_inventory_assessment() -> None:
    polyglot = validate_bytes(mutate(fixture_for("png"), "png-pdf-polyglot", format_id="png"))
    assert polyglot.security.polyglots.is_polyglot
    assert "pdf" in polyglot.security.polyglots.formats
    assert polyglot.security.risk_level == "high"

    macro = validate_bytes(mutate(fixture_for("docx"), "zip-macro", format_id="docx"))
    assert macro.security.inventory.suspicious_count >= 1
    assert macro.security.inventory.risk_level == "high"
    assert macro.security.risk_level == "high"


def test_truncation_is_classified_by_validation() -> None:
    payload = mutate(fixture_for("png"), "truncate", format_id="png")
    result = validate_bytes(payload, format_id="png")
    assert result.structural.truncated
    assert not result.structural.valid
