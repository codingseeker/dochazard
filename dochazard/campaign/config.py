from __future__ import annotations

from pathlib import Path
from typing import Any

from dochazard.callback import CallbackConfig
from dochazard.campaign.base import CampaignConfig, CampaignError

__all__ = ["load_campaign"]


def _scalar(value: str) -> object:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        return text[1:-1]
    lowered = text.lower()
    if lowered in {"true", "yes"}:
        return True
    if lowered in {"false", "no"}:
        return False
    if lowered in {"null", "~"}:
        return None
    try:
        return int(text, 10)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        return text


def _parse_block(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[object, int]:
    if start < len(lines) and lines[start][1].lstrip().startswith("- "):
        items: list[object] = []
        index = start
        while (
            index < len(lines)
            and lines[index][0] == indent
            and lines[index][1].lstrip().startswith("- ")
        ):
            raw = lines[index][1].lstrip()[2:].strip()
            if ":" in raw and not raw.startswith(("'", '"')):
                key, value = raw.split(":", 1)
                item_indent = indent + 2
                item_lines = [(item_indent, f"{key.strip()}: {value.strip()}")]
                child_index = index + 1
                while child_index < len(lines) and lines[child_index][0] > indent:
                    item_lines.append(lines[child_index])
                    child_index += 1
                item, _ = _parse_block(item_lines, 0, item_indent)
                items.append(item)
                index = child_index
            else:
                items.append(_scalar(raw))
                index += 1
        return items, index

    mapping: dict[str, object] = {}
    index = start
    while index < len(lines) and lines[index][0] == indent:
        raw = lines[index][1]
        if ":" not in raw:
            raise CampaignError(f"invalid campaign mapping line: {raw}")
        key, value = raw.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value:
            mapping[key] = _scalar(value)
            index += 1
        else:
            child_index = index + 1
            child_indent = None
            if child_index < len(lines) and lines[child_index][0] > indent:
                child_indent = lines[child_index][0]
            if child_indent is None:
                mapping[key] = None
                index += 1
            else:
                child, index = _parse_block(lines, child_index, child_indent)
                mapping[key] = child
    return mapping, index


def _parse_yaml(text: str) -> dict[str, Any]:
    lines: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        lines.append((len(raw_line) - len(raw_line.lstrip(" ")), raw_line.strip()))
    if not lines:
        return {}
    parsed, end = _parse_block(lines, 0, lines[0][0])
    if not isinstance(parsed, dict):
        raise CampaignError("campaign configuration must be a mapping")
    if end != len(lines):
        raise CampaignError("campaign configuration has invalid indentation")
    return parsed


def load_campaign(path: str | Path) -> CampaignConfig:
    source = Path(path)
    text = source.read_text(encoding="utf-8")
    if source.suffix.lower() == ".json" or text.lstrip().startswith("{"):
        import json

        payload = json.loads(text)
        return CampaignConfig(
            name=str(payload.get("name", "unnamed")),
            campaign_id=str(payload.get("campaign_id", "campaign-default")),
            description=str(payload.get("description", "")),
            modules=tuple(str(item) for item in payload.get("modules", [])),
            transforms_level=int(payload.get("transforms_level", 0)),
            seed=int(payload.get("seed", 0)),
            output_dir=str(payload.get("output_dir", "results")),
            processors=tuple(str(item) for item in payload.get("processors", [])),
            execution_timeout_seconds=float(payload.get("execution_timeout_seconds", 30.0)),
            max_documents=int(payload.get("max_documents", 50)),
            network_enabled=bool(payload.get("network_enabled", True)),
            callback=_callback_from_mapping(payload.get("callback") or {}),
            report_format=str(payload.get("report_format", "json")),
        )
    values = _parse_yaml(text)
    callback_payload = values.get("callback") or {}
    if not isinstance(callback_payload, dict):
        raise CampaignError("campaign callback must be a mapping")
    return CampaignConfig(
        name=str(values.get("name", "unnamed")),
        campaign_id=str(values.get("campaign_id", "campaign-default")),
        description=str(values.get("description") or ""),
        modules=tuple(str(item) for item in values.get("modules") or []),
        transforms_level=int(values.get("transforms_level") or 0),
        seed=int(values.get("seed") or 0),
        output_dir=str(values.get("output_dir") or "results"),
        processors=tuple(str(item) for item in values.get("processors") or []),
        execution_timeout_seconds=float(values.get("execution_timeout_seconds") or 30.0),
        max_documents=int(values.get("max_documents") or 50),
        network_enabled=bool(
            values.get("network_enabled") if values.get("network_enabled") is not None else True
        ),
        callback=_callback_from_mapping(callback_payload),
        report_format=str(values.get("report_format") or "json"),
    )


def _callback_from_mapping(payload: dict[str, Any]) -> CallbackConfig:
    from dochazard.callback import CallbackConfig

    if not payload:
        return CallbackConfig(base_url="http://127.0.0.1:8080/callback", network_enabled=True)
    base_url = str(payload.get("base_url") or "http://127.0.0.1:8080/callback")
    return CallbackConfig(
        base_url=base_url,
        method=str(payload.get("method") or "POST"),
        timeout_seconds=float(payload.get("timeout_seconds") or 10.0),
        network_enabled=bool(
            payload.get("network_enabled") if payload.get("network_enabled") is not None else True
        ),
        host=str(payload.get("host") or "127.0.0.1"),
    )
