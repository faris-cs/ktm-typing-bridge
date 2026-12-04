"""Loopback HTTP bridge between the Chrome extension and macOS keyboard."""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from human_typer import stop_current, type_word


HOST = "127.0.0.1"
PORT = 8765
_ALLOWED_ORIGIN = re.compile(
    r"^(?:chrome-extension://[a-p]{32}|https?://(?:[a-z0-9-]+\.)*(?:ieeektm\.org|monkeytype\.com)(?::\d+)?)$"
)


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "KTMBridge/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        print("bridge: " + format % args)

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin", "")
        if origin and _ALLOWED_ORIGIN.fullmatch(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _respond(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            self._respond(200, {"ok": True, "service": "KTM bridge"})
        else:
            self._respond(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:
        if self.path == "/stop":
            stop_current()
            self._respond(200, {"ok": True, "stopping": True})
            return
        if self.path != "/type":
            self._respond(404, {"ok": False, "error": "not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 4096:
                raise ValueError("request body must be between 1 and 4096 bytes")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("JSON body must be an object")
            result = type_word(body.get("word"), body.get("wpm", 135), body.get("add_space", True))
            self._respond(200, result)
        except RuntimeError as exc:
            self._respond(409, {"ok": False, "error": str(exc)})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._respond(400, {"ok": False, "error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            stop_current()


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), BridgeHandler)
    server.daemon_threads = True
    print(f"KTM typing bridge listening at http://{HOST}:{PORT}")
    print("Keep this terminal open. Press Ctrl+C to stop the server.")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping bridge...")
        stop_current()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
