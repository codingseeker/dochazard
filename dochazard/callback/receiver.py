from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from urllib.parse import parse_qs, urlparse

from dochazard.callback.base import CallbackConfig, CallbackEvent
from dochazard.callback.store import CallbackEventStore

__all__ = ["LocalCallbackReceiver"]


class LocalCallbackReceiver:
    def __init__(self, *, config: CallbackConfig, store: CallbackEventStore) -> None:
        self.config = config
        self.store = store
        self.server: ThreadingHTTPServer | None = None
        self._thread: Thread | None = None
        self._stop_event = Event()

    def start(self) -> int:
        if self.server is not None:
            raise RuntimeError("callback receiver is already running")
        server = ThreadingHTTPServer((self.config.host, self.config.port or 0), _Handler)
        server.daemon_threads = True
        self.server = server
        self._thread = Thread(target=server.serve_forever, daemon=True)
        self._thread.start()
        self._stop_event.clear()
        self._stop_event.wait()
        return int(server.server_address[1])

    def stop(self) -> None:
        self._stop_event.set()
        if self.server is None:
            return
        self.server.shutdown()
        self.server.server_close()
        self.server = None
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def address(self) -> tuple[str, int]:
        if self.server is None:
            raise RuntimeError("callback receiver is not running")
        address = self.server.server_address
        return str(address[0]), int(address[1])

    def wait(self) -> None:
        self._stop_event.wait()


class _Handler(BaseHTTPRequestHandler):
    store: CallbackEventStore

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        correlation_id = (query.get("correlation_id") or [""])[0]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else b""
        event = CallbackEvent(
            event_id=f"evt-{abs(hash((self.path, body))) % 100000000}",
            campaign_id="local",
            module_id="callback",
            artifact_sha256="",
            correlation_id=correlation_id,
            timestamp="1970-01-01T00:00:00Z",
            method="POST",
            url=self.path,
            request_metadata={"content_length": length},
            status="received",
        )
        self.store.add(event)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, format: str, *args: object) -> None:
        return
