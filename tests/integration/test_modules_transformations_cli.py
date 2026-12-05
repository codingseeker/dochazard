from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dochazard.cli import app
from dochazard.core.validation import validate_pdf_file

runner = CliRunner()


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "dochazard.toml").write_text('[dochazard]\noutput_dir = "artifacts"\nseed = 0\n')
    return tmp_path


def test_modules_list_json(workdir: Path) -> None:
    result = runner.invoke(app, ["modules", "list", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 40
    categories = {module["category"] for module in payload["modules"]}
    assert categories == {
        "actions",
        "annotations",
        "embedded-content",
        "forms",
        "javascript",
        "metadata",
    }


def test_modules_list_category(workdir: Path) -> None:
    result = runner.invoke(
        app,
        ["modules", "list", "--category", "javascript", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 8
    assert all(module["category"] == "javascript" for module in payload["modules"])
    assert all(module["id"].startswith("PDF-JS-") for module in payload["modules"])


def test_modules_list_unknown_category(workdir: Path) -> None:
    result = runner.invoke(app, ["modules", "list", "--category", "ssrf"])
    assert result.exit_code == 2


def test_modules_info(workdir: Path) -> None:
    result = runner.invoke(app, ["modules", "info", "PDF-ACTION-001", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["id"] == "PDF-ACTION-001"
    assert payload["category"] == "actions"
    assert payload["safety_classification"] == "controlled"
    assert payload["references"]
    assert payload["expected_document_behavior"]


def test_modules_info_unknown(workdir: Path) -> None:
    result = runner.invoke(app, ["modules", "info", "PDF-MISSING-001"])
    assert result.exit_code == 2


def test_modules_categories(workdir: Path) -> None:
    result = runner.invoke(app, ["modules", "categories", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["categories"] == [
        "actions",
        "annotations",
        "embedded-content",
        "forms",
        "javascript",
        "metadata",
    ]


def test_generate_single_module(workdir: Path) -> None:
    result = runner.invoke(
        app,
        ["generate", "--module", "PDF-JS-001", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["module"] == "PDF-JS-001"
    assert payload["validation"]["valid"] is True
    assert Path(payload["path"]).is_file()
    assert validate_pdf_file(Path(payload["path"])).valid
    assert payload["sha256"] == validate_pdf_file(Path(payload["path"])).sha256


def test_generate_multiple_modules(workdir: Path) -> None:
    output = workdir / "modules"
    result = runner.invoke(
        app,
        [
            "generate",
            "--module",
            "PDF-ACTION-001,PDF-ACTION-002",
            "--output",
            str(output),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 2
    assert {item["module"] for item in payload["artifacts"]} == {
        "PDF-ACTION-001",
        "PDF-ACTION-002",
    }
    assert {path.name for path in output.iterdir()} == {
        "pdf-action-001.pdf",
        "pdf-action-002.pdf",
    }


def test_generate_category(workdir: Path) -> None:
    output = workdir / "metadata"
    result = runner.invoke(
        app,
        ["generate", "--category", "metadata", "--output", str(output), "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 6
    assert all(item["category"] == "metadata" for item in payload["artifacts"])
    assert len(list(output.glob("*.pdf"))) == 6


def test_generate_all_modules(workdir: Path) -> None:
    output = workdir / "all"
    result = runner.invoke(
        app,
        ["generate", "--all", "--output", str(output), "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 40
    assert len(list(output.glob("*.pdf"))) == 40


def test_generate_list_json(workdir: Path) -> None:
    result = runner.invoke(app, ["generate", "--list", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 40


def test_generate_excludes_modules(workdir: Path) -> None:
    output = workdir / "excluded"
    result = runner.invoke(
        app,
        [
            "generate",
            "--category",
            "actions",
            "--exclude",
            "PDF-ACTION-001,PDF-ACTION-002",
            "--output",
            str(output),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 6
    ids = {item["module"] for item in payload["artifacts"]}
    assert "PDF-ACTION-001" not in ids
    assert "PDF-ACTION-003" in ids


def test_generate_rejects_invalid_exclusion(workdir: Path) -> None:
    result = runner.invoke(
        app,
        ["generate", "--all", "--exclude", "PDF-MISSING-001"],
    )
    assert result.exit_code == 2


def test_generate_exclude_without_selection(workdir: Path) -> None:
    result = runner.invoke(app, ["generate", "--exclude", "PDF-ACTION-001"])
    assert result.exit_code == 2


def test_generate_conflicting_selection(workdir: Path) -> None:
    result = runner.invoke(
        app,
        [
            "generate",
            "--module",
            "PDF-ACTION-001",
            "--category",
            "actions",
        ],
    )
    assert result.exit_code == 2


def test_generate_multiple_modules_need_directory(workdir: Path) -> None:
    target = workdir / "single.pdf"
    result = runner.invoke(
        app,
        ["generate", "--all", "--output", str(target)],
    )
    assert result.exit_code == 2
    assert "output directory" in result.output


def test_generate_module_refuses_overwrite(workdir: Path) -> None:
    target = workdir / "module.pdf"
    first = runner.invoke(
        app,
        ["generate", "--module", "PDF-ACTION-001", "--output", str(target)],
    )
    assert first.exit_code == 0, first.output
    second = runner.invoke(
        app,
        ["generate", "--module", "PDF-ACTION-001", "--output", str(target)],
    )
    assert second.exit_code == 1
    assert "refusing to overwrite" in second.output
    third = runner.invoke(
        app,
        ["generate", "--module", "PDF-ACTION-001", "--output", str(target), "--force"],
    )
    assert third.exit_code == 0, third.output


def test_generate_module_is_reproducible(workdir: Path) -> None:
    first = runner.invoke(
        app,
        [
            "generate",
            "--module",
            "PDF-ACTION-001",
            "--seed",
            "9",
            "--output",
            str(workdir / "a.pdf"),
            "--json",
        ],
    )
    second = runner.invoke(
        app,
        [
            "generate",
            "--module",
            "PDF-ACTION-001",
            "--seed",
            "9",
            "--output",
            str(workdir / "b.pdf"),
            "--json",
        ],
    )
    assert first.exit_code == 0
    assert second.exit_code == 0
    assert json.loads(first.output)["sha256"] == json.loads(second.output)["sha256"]


def test_transform_list_json(workdir: Path) -> None:
    result = runner.invoke(app, ["transform", "--list", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 19
    ids = {item["id"] for item in payload["transformations"]}
    assert "identity" in ids
    assert "malformed-stream-length" in ids


def test_transform_level_two(workdir: Path, minimal_pdf_path: Path) -> None:
    output = workdir / "transformed.pdf"
    result = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--level",
            "2",
            "--seed",
            "4",
            "--output",
            str(output),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["expected_validity"] == "valid"
    assert payload["validity_status"] == "verified-valid"
    assert payload["validation"]["valid"] is True
    assert output.is_file()
    assert validate_pdf_file(output).valid
    assert payload["sha256"] == validate_pdf_file(output).sha256


def test_transform_malformed_level(workdir: Path, minimal_pdf_path: Path) -> None:
    output = workdir / "malformed.pdf"
    result = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--level",
            "4",
            "--output",
            str(output),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["expected_validity"] == "invalid"
    assert payload["validity_status"] == "verified-invalid"
    assert payload["validation"]["valid"] is False


def test_transform_without_validation(workdir: Path, minimal_pdf_path: Path) -> None:
    output = workdir / "unchecked.pdf"
    result = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--level",
            "4",
            "--output",
            str(output),
            "--no-validate",
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["validation"] is None
    assert payload["validity_status"] == "validation-skipped"


def test_transform_specific_transformation(
    workdir: Path,
    minimal_pdf_path: Path,
) -> None:
    output = workdir / "hex.pdf"
    result = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--transform",
            "name-encoding-hex",
            "--output",
            str(output),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["transformations"] == ["name-encoding-hex"]
    assert b"/#54#79#70#65" in output.read_bytes()


def test_transform_is_reproducible(workdir: Path, minimal_pdf_path: Path) -> None:
    first = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--level",
            "3",
            "--seed",
            "12",
            "--output",
            str(workdir / "a.pdf"),
            "--json",
        ],
    )
    second = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--level",
            "3",
            "--seed",
            "12",
            "--output",
            str(workdir / "b.pdf"),
            "--json",
        ],
    )
    assert first.exit_code == 0
    assert second.exit_code == 0
    assert json.loads(first.output)["sha256"] == json.loads(second.output)["sha256"]


def test_transform_rejects_invalid_selection(
    workdir: Path,
    minimal_pdf_path: Path,
) -> None:
    result = runner.invoke(
        app,
        [
            "transform",
            str(minimal_pdf_path),
            "--transform",
            "name-encoding-hex",
            "--level",
            "2",
        ],
    )
    assert result.exit_code == 2


def test_transform_rejects_unknown_transformation(
    workdir: Path,
    minimal_pdf_path: Path,
) -> None:
    result = runner.invoke(
        app,
        ["transform", str(minimal_pdf_path), "--transform", "missing-transformation"],
    )
    assert result.exit_code == 2


def test_transform_rejects_negative_seed(
    workdir: Path,
    minimal_pdf_path: Path,
) -> None:
    result = runner.invoke(
        app,
        ["transform", str(minimal_pdf_path), "--seed", "-1"],
    )
    assert result.exit_code == 2


def test_transform_requires_input(workdir: Path) -> None:
    result = runner.invoke(app, ["transform"])
    assert result.exit_code == 2


def test_transform_rejects_unloadable_input(workdir: Path) -> None:
    source = workdir / "invalid.pdf"
    source.write_bytes(b"not a pdf")
    result = runner.invoke(app, ["transform", str(source)])
    assert result.exit_code == 1


def test_transform_refuses_overwrite(
    workdir: Path,
    minimal_pdf_path: Path,
) -> None:
    output = workdir / "same.pdf"
    first = runner.invoke(
        app,
        ["transform", str(minimal_pdf_path), "--output", str(output)],
    )
    assert first.exit_code == 0, first.output
    second = runner.invoke(
        app,
        ["transform", str(minimal_pdf_path), "--output", str(output)],
    )
    assert second.exit_code == 1
    assert "refusing to overwrite" in second.output
