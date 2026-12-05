from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from dochazard.formats import detect_format, scan_polyglots, validate_bytes
from dochazard.testing import fixture_for, fixture_ids, mutate

pytestmark = pytest.mark.property


@settings(max_examples=40, deadline=None)
@given(st.sampled_from(fixture_ids()), st.integers(min_value=0, max_value=200))
def test_fixture_generation_is_deterministic(format_id: str, seed: int) -> None:
    first = fixture_for(format_id, seed=seed)
    second = fixture_for(format_id, seed=seed)
    assert first == second
    detection = detect_format(first)
    assert detection is not None
    assert detection.format_id == format_id


@settings(max_examples=30, deadline=None)
@given(
    st.sampled_from(fixture_ids()),
    st.sampled_from(["truncate", "flip-byte", "append-trailing"]),
    st.integers(min_value=0, max_value=20),
)
def test_generic_mutations_do_not_crash_inspection(
    format_id: str, mutation_id: str, seed: int
) -> None:
    payload = mutate(fixture_for(format_id, seed=seed), mutation_id, format_id=format_id, seed=seed)
    result = validate_bytes(payload, format_id=format_id)
    assert result.format_id == format_id
    assert isinstance(result.structural.valid, bool)
    assert isinstance(result.security.risk_level, str)


@settings(max_examples=60, deadline=None)
@given(st.binary(max_size=4096))
def test_polyglot_scan_handles_arbitrary_bytes(data: bytes) -> None:
    report = scan_polyglots(data)
    assert isinstance(report.signatures, tuple)
    assert isinstance(report.indicators, tuple)
