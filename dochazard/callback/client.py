from __future__ import annotations

import json
from dataclasses import replace
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from dochazard.callback.base import CallbackConfig, CallbackError, CallbackEvent

__all__ = ["CallbackClient"]


class CallbackClient:
    def send(self, event: CallbackEvent, config: CallbackConfig) -> CallbackEvent:
        if not config.network_enabled:
            raise CallbackError("network disabled")
        if config.method != "POST":
            raise CallbackError("callback method must be POST")
        url = self._validate_url(event.url)
        payload = json.dumps(event.to_dict()).encode("utf-8")
        request = Request(
            url, data=payload, method=config.method, headers={"Content-Type": "application/json"}
        )
        try:
            with urlopen(request, timeout=config.timeout_seconds) as response:
                status_code = int(response.status)
        except (HTTPError, URLError) as exc:
            return replace(
                event, status="failed", error=str(exc), response_metadata={"status_code": None}
            )
        return replace(event, status="received", response_metadata={"status_code": status_code})

    def _validate_url(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise CallbackError("callback url must use http or https")
        return url
