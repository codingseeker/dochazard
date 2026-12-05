from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = ["CallbackConfig", "CallbackError", "CallbackEvent"]


class CallbackError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CallbackConfig:
    base_url: str
    method: str = "POST"
    timeout_seconds: float = 10.0
    network_enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.base_url, str) or not self.base_url.strip():
            raise CallbackError("callback base_url must be a non-empty string")
        if self.method != "POST":
            raise CallbackError("callback method must be POST")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or self.timeout_seconds <= 0
        ):
            raise CallbackError("callback timeout_seconds must be positive")
        if not isinstance(self.network_enabled, bool):
            raise CallbackError("callback network_enabled must be a boolean")
        if not isinstance(self.host, str) or not self.host.strip():
            raise CallbackError("callback host must be a non-empty string")
        if isinstance(self.port, bool) or not isinstance(self.port, int) or self.port < 0:
            raise CallbackError("callback port must be a non-negative integer")

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_url": self.base_url,
            "method": self.method,
            "timeout_seconds": self.timeout_seconds,
            "network_enabled": self.network_enabled,
            "host": self.host,
            "port": self.port,
        }


@dataclass(frozen=True, slots=True)
class CallbackEvent:
    event_id: str
    campaign_id: str
    module_id: str
    artifact_sha256: str
    correlation_id: str
    timestamp: str
    method: str
    url: str
    request_metadata: dict[str, Any] = field(default_factory=dict)
    response_metadata: dict[str, Any] | None = None
    status: str = "pending"
    error: str | None = None
    source: str = "internal"

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "campaign_id": self.campaign_id,
            "module_id": self.module_id,
            "artifact_sha256": self.artifact_sha256,
            "correlation_id": self.correlation_id,
            "timestamp": self.timestamp,
            "method": self.method,
            "url": self.url,
            "request_metadata": dict(self.request_metadata),
            "response_metadata": dict(self.response_metadata)
            if self.response_metadata is not None
            else None,
            "status": self.status,
            "error": self.error,
            "source": self.source,
        }
