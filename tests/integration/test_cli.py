"""CLI smoke and integration tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dochazard import __version__
from dochazard.cli import app
from dochazard.core.validation import validate_pdf_file

runner = CliRunner()


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "dochazard.toml").write_text('[dochazard]\noutput_dir = "artifacts"\nseed = 0\n')
    return tmp_path


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"dochazard {__version__}" in result.output


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("doctor", "generate", "validate", "config"):
        assert command in result.output


def test_doctor_json(workdir: Path) -> None:
    result = runner.invoke(app, ["doctor", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["ok"] is True
    names = {check["name"] for check in payload["checks"]}
    assert {"python", "package", "output_directory", "configuration"} <= names


def test_generate_and_validate(workdir: Path) -> None:
    target = workdir / "artifact.pdf"
    result = runner.invoke(
        app,
        ["generate", "--output", str(target), "--seed", "11", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "generated"
    assert payload["validation"]["valid"] is True
    assert target.is_file()
    assert payload["sha256"] == validate_pdf_file(target).sha256

    result = runner.invoke(app, ["validate", str(target), "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["status"] == "ok"
    assert report["valid"] == 1


def test_generate_to_directory(workdir: Path) -> None:
    result = runner.invoke(app, ["generate", "--output", "out"])
    assert result.exit_code == 0, result.output
    assert (workdir / "out" / "minimal.pdf").is_file()


def test_generate_refuses_overwrite(workdir: Path) -> None:
    target = workdir / "artifact.pdf"
    assert runner.invoke(app, ["generate", "--output", str(target)]).exit_code == 0
    result = runner.invoke(app, ["generate", "--output", str(target)])
    assert result.exit_code == 1
    assert "refusing to overwrite" in result.output

    result = runner.invoke(app, ["generate", "--output", str(target), "--force"])
    assert result.exit_code == 0, result.output


def test_generate_rejects_negative_seed(workdir: Path) -> None:
    result = runner.invoke(app, ["generate", "--seed", "-1"])
    assert result.exit_code == 2


def test_validate_invalid_document(workdir: Path) -> None:
    target = workdir / "invalid.pdf"
    target.write_bytes(b"not a pdf")
    result = runner.invoke(app, ["validate", str(target), "--json"])
    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert payload["status"] == "failed"
    assert payload["invalid"] == 1


def test_validate_directory(workdir: Path) -> None:
    directory = workdir / "pdfs"
    directory.mkdir()
    assert runner.invoke(app, ["generate", "--output", str(directory / "a.pdf")]).exit_code == 0
    assert runner.invoke(app, ["generate", "--output", str(directory / "b.pdf")]).exit_code == 0
    result = runner.invoke(app, ["validate", str(directory), "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["checked"] == 2


def test_validate_empty_directory(workdir: Path) -> None:
    directory = workdir / "empty"
    directory.mkdir()
    result = runner.invoke(app, ["validate", str(directory)])
    assert result.exit_code == 1


def test_config_show(workdir: Path) -> None:
    result = runner.invoke(app, ["config", "show", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["output_dir"] == "artifacts"
    assert payload["config_path"] == str(workdir / "dochazard.toml")


def test_config_path(workdir: Path) -> None:
    result = runner.invoke(app, ["config", "path"])
    assert result.exit_code == 0
    assert str(workdir / "dochazard.toml") in result.output


def test_conflicting_global_flags(workdir: Path) -> None:
    result = runner.invoke(app, ["--quiet", "--verbose", "doctor"])
    assert result.exit_code == 2


def test_invalid_log_format(workdir: Path) -> None:
    result = runner.invoke(app, ["--log-format", "xml", "doctor"])
    assert result.exit_code == 2


def test_quiet_and_verbose_long_names(workdir: Path) -> None:
    result = runner.invoke(app, ["--verbose", "doctor", "--json"])
    assert result.exit_code == 0
    json.loads(result.stdout)
    assert "configuration loaded" in result.stderr


def test_json_logging_does_not_pollute_stdout(workdir: Path) -> None:
    result = runner.invoke(
        app,
        ["--verbose", "--log-format", "json", "doctor", "--json"],
    )
    assert result.exit_code == 0
    json.loads(result.stdout)
    records = [json.loads(line) for line in result.stderr.splitlines() if line.strip()]
    assert records
    assert all("timestamp" in record and "level" in record for record in records)
    assert any(record["message"] == "configuration loaded" for record in records)


def test_generate_json_has_deterministic_hash(workdir: Path) -> None:
    first = runner.invoke(app, ["generate", "--output", str(workdir / "a.pdf"), "--json"])
    second = runner.invoke(app, ["generate", "--output", str(workdir / "b.pdf"), "--json"])
    assert first.exit_code == 0
    assert second.exit_code == 0
    assert json.loads(first.output)["sha256"] == json.loads(second.output)["sha256"]
