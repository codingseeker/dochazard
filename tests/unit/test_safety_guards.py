from __future__ import annotations

import socket
import subprocess
from pathlib import Path

import pytest

from dochazard.formats import inspect_bytes, validate_bytes
from dochazard.processors.adapters import ProcessorAdapter
from dochazard.processors.base import ProcessorOperation
from dochazard.testing import fixture_for, fixture_ids


def test_generation_and_inspection_do_not_use_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: object, **kwargs: object) -> object:
        raise AssertionError("network access is not allowed")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    for format_id in fixture_ids():
        payload = fixture_for(format_id, seed=2)
        report = inspect_bytes(payload, format_id=format_id)
        assert report.format_id == format_id
        validation = validate_bytes(payload, format_id=format_id)
        assert validation.format_id == format_id


def test_processor_adapter_uses_shell_free_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append({"args": args, "kwargs": kwargs})
        return subprocess.CompletedProcess(args=args[0], returncode=0, stdout=b"ok", stderr=b"")

    monkeypatch.setattr("dochazard.processors.adapters.shutil.which", lambda name: "/usr/bin/true")
    monkeypatch.setattr("dochazard.processors.adapters.subprocess.run", fake_run)
    adapter = ProcessorAdapter(
        name="file",
        executable="file",
        supported_operations=("detect",),
        supported_formats=("txt",),
        operations=(ProcessorOperation("detect", "txt", "type detection"),),
    )
    result = adapter.run("/tmp/sample.txt", "detect", format_id="txt")
    assert result.returncode == 0
    assert calls
    call = calls[0]
    command = call["args"][0]
    kwargs = call["kwargs"]
    assert isinstance(command, list)
    assert kwargs["shell"] is False
    assert kwargs["timeout"] == 30.0
    assert kwargs["capture_output"] is True


def test_no_auto_open_apis_in_source() -> None:
    root = Path(__file__).resolve().parents[2] / "dochazard"
    forbidden = ("webbrowser", "os.startfile", "subprocess.Popen", "os.system(", "xdg-open")
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{token} found in {path}"


def test_resource_limits_are_enforced() -> None:
    from dochazard.formats import InspectionLimits, inspect_bytes
    from dochazard.formats.base import FormatInspectionError

    payload = fixture_for("txt", seed=0)
    with pytest.raises(FormatInspectionError):
        inspect_bytes(payload, format_id="txt", limits=InspectionLimits(max_bytes=4))
    gzip_payload = fixture_for("gzip", seed=0)
    report = inspect_bytes(
        gzip_payload, format_id="gzip", limits=InspectionLimits(max_uncompressed_bytes=4)
    )
    assert report.format_id == "gzip"
    assert any(
        "limit" in finding.code or "limit" in finding.message.lower() for finding in report.findings
    )
