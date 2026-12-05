from __future__ import annotations

import json

import pytest

from dochazard.callback import (
    CallbackClient,
    CallbackConfig,
    CallbackEvent,
    CallbackEventStore,
    LocalCallbackReceiver,
    make_correlation_id,
)
from dochazard.utils.hashing import sha256_bytes


def test_event_store_export_contains_events() -> None:
    store = CallbackEventStore()
    event = CallbackEvent(
        event_id="evt-1",
        campaign_id="campaign-1",
        module_id="PDF-ACTION-001",
        artifact_sha256=sha256_bytes(b"x"),
        correlation_id="corr-1",
        timestamp="2026-12-05T00:00:00Z",
        method="POST",
        url="http://127.0.0.1:8080/callback",
        status="received",
    )
    store.add(event)
    payload = json.loads(store.export_json())
    assert payload[0]["event_id"] == "evt-1"
    assert payload[0]["module_id"] == "PDF-ACTION-001"


def test_callback_client_rejects_disabled_network() -> None:
    client = CallbackClient()
    event = CallbackEvent(
        event_id="evt-2",
        campaign_id="campaign-1",
        module_id="PDF-ACTION-001",
        artifact_sha256="abc",
        correlation_id="corr-2",
        timestamp="2026-12-05T00:00:00Z",
        method="POST",
        url="http://127.0.0.1:8080/callback",
        status="pending",
    )
    with pytest.raises(ValueError):
        client.send(
            event, CallbackConfig(base_url="http://127.0.0.1:8080/callback", network_enabled=False)
        )


def test_callback_client_rejects_invalid_url() -> None:
    client = CallbackClient()
    event = CallbackEvent(
        event_id="evt-3",
        campaign_id="campaign-1",
        module_id="PDF-ACTION-001",
        artifact_sha256="abc",
        correlation_id="corr-3",
        timestamp="2026-12-05T00:00:00Z",
        method="POST",
        url="ftp://127.0.0.1:8080/callback",
        status="pending",
    )
    with pytest.raises(ValueError):
        client.send(event, CallbackConfig(base_url="http://127.0.0.1:8080/callback"))


def test_correlation_ids_are_deterministic() -> None:
    first = make_correlation_id(
        seed=7,
        campaign_id="campaign-1",
        module_id="PDF-ACTION-001",
        artifact_sha256="abc",
    )
    second = make_correlation_id(
        seed=7,
        campaign_id="campaign-1",
        module_id="PDF-ACTION-001",
        artifact_sha256="abc",
    )
    assert first == second
    assert len(first) == 32


def test_local_callback_receiver_roundtrip() -> None:
    store = CallbackEventStore()
    client = CallbackClient()
    config = CallbackConfig(
        base_url="http://127.0.0.1:8080/callback",
        host="127.0.0.1",
        port=0,
        network_enabled=True,
    )
    receiver = LocalCallbackReceiver(config=config, store=store)
    port = receiver.start()
    try:
        event = CallbackEvent(
            event_id="evt-roundtrip",
            campaign_id="campaign-1",
            module_id="PDF-ACTION-001",
            artifact_sha256="abc",
            correlation_id="corr-roundtrip",
            timestamp="2026-12-05T00:00:00Z",
            method="POST",
            url=f"http://127.0.0.1:{port}/callback?correlation_id=corr-roundtrip",
            status="pending",
        )
        sent = client.send(event, config)
        assert sent.status == "received"
        events = store.list(campaign_id="campaign-1")
        assert len(events) == 1
        assert events[0].correlation_id == "corr-roundtrip"
    finally:
        receiver.stop()
