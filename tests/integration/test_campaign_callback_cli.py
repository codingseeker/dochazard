from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from dochazard.cli import app
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf

runner = CliRunner()


def _campaign_path(tmp_path: Path) -> Path:
    path = tmp_path / "campaign.json"
    path.write_text(
        json.dumps(
            {
                "name": "campaign-1",
                "campaign_id": "camp-1",
                "modules": ["PDF-ACTION-001"],
                "transforms_level": 0,
                "seed": 0,
                "output_dir": "results",
                "processors": [],
                "max_documents": 1,
                "network_enabled": False,
                "callback": {"base_url": "http://127.0.0.1:8080/callback"},
            }
        ),
        encoding="utf-8",
    )
    return path


def test_targets_list_json() -> None:
    result = runner.invoke(app, ["targets", "list", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert "pdfinfo" in {item["name"] for item in payload["processors"]}


def test_targets_check_json() -> None:
    result = runner.invoke(app, ["targets", "check", "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert len(payload["processors"]) > 0


def test_campaign_run_json(tmp_path: Path) -> None:
    config = _campaign_path(tmp_path)
    result = runner.invoke(app, ["campaign", "run", "--config", str(config), "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "completed"
    assert payload["generated_count"] == 1


def test_campaign_report_markdown(tmp_path: Path) -> None:
    config = _campaign_path(tmp_path)
    result = runner.invoke(
        app, ["campaign", "report", "--config", str(config), "--format", "markdown"]
    )
    assert result.exit_code == 0, result.output
    assert "DocHazard Campaign Report" in result.output


def test_top_level_report_json(tmp_path: Path) -> None:
    config = _campaign_path(tmp_path)
    result = runner.invoke(app, ["report", "--config", str(config), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["campaign_id"] == "camp-1"


def test_differential_run_json(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.pdf"
    artifact.write_bytes(generate_minimal_pdf(DocumentSpec(seed=3)))
    result = runner.invoke(
        app,
        ["differential", "--artifact", str(artifact), "--processors", "pdfinfo", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["status"] == "equivalent"
