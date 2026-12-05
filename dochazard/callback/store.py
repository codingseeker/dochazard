from __future__ import annotations

import json

from dochazard.callback.base import CallbackEvent

__all__ = ["CallbackEventStore"]


class CallbackEventStore:
    def __init__(self) -> None:
        self._events: list[CallbackEvent] = []

    def add(self, event: CallbackEvent) -> CallbackEvent:
        self._events.append(event)
        return event

    def get(self, event_id: str) -> CallbackEvent | None:
        for event in self._events:
            if event.event_id == event_id:
                return event
        return None

    def list(self, *, campaign_id: str | None = None) -> tuple[CallbackEvent, ...]:
        events = [
            event
            for event in self._events
            if campaign_id is None or event.campaign_id == campaign_id
        ]
        return tuple(events)

    def export_json(self) -> str:
        return json.dumps([event.to_dict() for event in self._events], indent=2, sort_keys=True)
