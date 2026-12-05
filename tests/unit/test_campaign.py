from __future__ import annotations

import json

import pytest

from dochazard.callback import CallbackClient, CallbackConfig, CallbackEventStore
from dochazard.campaign import CampaignConfig, load_campaign
from dochazard.campaign.base import CampaignError
from dochazard.campaign.engine import run_campaign
from dochazard.modules.registry import get_registry
from dochazard.processors import create_processor_manager


def _config(**overrides: object) -> CampaignConfig:
    values = {
        "name": "campaign-1",
        "campaign_id": "camp-1",
        "modules": ("PDF-ACTION-001",),
        "transforms_level": 0,
        "seed": 0,
        "output_dir": "results",
        "processors": (),
        "execution_timeout_seconds": 30.0,
        "max_documents": 1,
        "network_enabled": False,
        "callback": CallbackConfig(base_url="http://127.0.0.1:8080/callback"),
    }
    values.update(overrides)
    return CampaignConfig(**values)  # type: ignore[arg-type]


def test_campaign_config_rejects_invalid_values() -> None:
    with pytest.raises(CampaignError):
        CampaignConfig(
            name="",
            campaign_id="camp-1",
            callback=CallbackConfig(base_url="http://127.0.0.1:8080/callback"),
        )
    with pytest.raises(CampaignError):
        CampaignConfig(
            name="camp",
            campaign_id="",
            callback=CallbackConfig(base_url="http://127.0.0.1:8080/callback"),
        )
    with pytest.raises(CampaignError):
        CampaignConfig(
            name="camp",
            campaign_id="camp",
            modules=(),
            transforms_level=5,
            callback=CallbackConfig(base_url="http://127.0.0.1:8080/callback"),
        )


def test_campaign_loader_reads_json(tmp_path) -> None:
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
    campaign = load_campaign(path)
    assert campaign.campaign_id == "camp-1"
    assert campaign.modules == ("PDF-ACTION-001",)


def test_campaign_runner_completes_one_module(tmp_path) -> None:
    result = run_campaign(
        _config(),
        registry=get_registry(),
        callback_store=CallbackEventStore(),
        callback_client=CallbackClient(),
        processor_manager=create_processor_manager(),
        artifact_dir=tmp_path,
    )
    assert result.status == "completed"
    assert result.generated_count == 1
    assert len(result.tests) == 1
    assert result.tests[0].module_id == "PDF-ACTION-001"


def test_campaign_runner_isolates_failures(tmp_path) -> None:
    result = run_campaign(
        _config(modules=("PDF-ACTION-001", "PDF-MISSING-001"), max_documents=10),
        registry=get_registry(),
        callback_store=CallbackEventStore(),
        callback_client=CallbackClient(),
        processor_manager=create_processor_manager(),
        artifact_dir=tmp_path,
    )
    assert result.status == "failed"
    assert len(result.errors) == 1
    assert len(result.tests) == 1
