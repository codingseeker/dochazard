from __future__ import annotations

from pathlib import Path

from dochazard.formats import detect_format, format_infos, inspect_file, validate_file
from dochazard.testing import fixture_for, mutate


def test_every_registered_format_fixture_round_trips(tmp_path: Path) -> None:
    for info in format_infos():
        payload = fixture_for(info.format_id, seed=11)
        path = tmp_path / f"{info.format_id}.bin"
        path.write_bytes(payload)
        detection = detect_format(payload)
        assert detection is not None
        assert detection.format_id == info.format_id
        report = inspect_file(path, format_id=info.format_id)
        assert report.format_id == info.format_id
        assert report.detected
        validation = validate_file(path)
        assert validation.format_id == info.format_id
        assert validation.structural.detected
        assert validation.valid


def test_every_registered_format_has_malformed_fixture(tmp_path: Path) -> None:
    for info in format_infos():
        source = fixture_for(info.format_id, seed=3)
        mutated = mutate(source, "truncate", format_id=info.format_id, seed=1)
        path = tmp_path / f"{info.format_id}-truncated.bin"
        path.write_bytes(mutated)
        result = validate_file(path, format_id=info.format_id)
        assert result.format_id == info.format_id
        assert result.report is not None
