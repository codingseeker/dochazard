from __future__ import annotations

import json

from dochazard.callback import CallbackConfig
from dochazard.campaign import CampaignConfig
from dochazard.campaign.result import CampaignResult, CampaignTestResult
from dochazard.reports import build_json_report, build_markdown_report


def _campaign_result() -> CampaignResult:
    test = CampaignTestResult(
        module_id="PDF-ACTION-001",
        artifact_sha256="abc",
        transformed_sha256="def",
        artifact_path="/tmp/opencode/dh-final/pdf-action-001.pdf",
        validation_status="verified-valid",
    )
    return CampaignResult(
        campaign_id="camp-1", status="completed", tests=(test,), generated_count=1
    )


def _campaign() -> CampaignConfig:
    return CampaignConfig(
        name="campaign-1",
        campaign_id="camp-1",
        modules=("PDF-ACTION-001",),
        callback=CallbackConfig(base_url="http://127.0.0.1:8080/callback"),
    )


def test_json_report_contains_required_fields() -> None:
    report = build_json_report(
        campaign_result=_campaign_result(), campaign=_campaign(), project_version="1.0.0"
    )
    payload = json.loads(json.dumps(report))
    assert payload["project_version"] == "1.0.0"
    assert payload["campaign_id"] == "camp-1"
    assert payload["status"] == "completed"
    assert payload["tests"][0]["module_id"] == "PDF-ACTION-001"


def test_markdown_report_contains_required_sections() -> None:
    report = build_json_report(
        campaign_result=_campaign_result(), campaign=_campaign(), project_version="1.0.0"
    )
    markdown = build_markdown_report(report)
    for section in (
        "Executive summary",
        "Scope and configuration",
        "Test coverage",
        "Generated artifacts",
        "Processor compatibility",
        "Observed behavior",
        "Confirmed external interactions",
        "Errors and failures",
        "Evidence",
        "Limitations",
        "Reproduction instructions",
    ):
        assert section in markdown
