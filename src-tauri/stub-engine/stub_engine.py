# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stand-in for the Tally engine until the real one (issue #4) is wired in.

It follows the launch contract in src-tauri/ENGINE.md and nothing more, so
the shell can be built and tested on its own. Standard library only.

Routes, all behind the bearer token:
  GET /health          200 {"status": "ok", "engine": "stub"}
  GET /slow?seconds=N  waits N seconds (default 30), for testing cancel
  GET /crash           exits at once with code 3, for testing restart
"""

import hmac
import ipaddress
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ALLOWED_ORIGINS = {
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
}


def read_settings():
    host = os.environ.get("TALLY_ENGINE_HOST", "")
    port = os.environ.get("TALLY_ENGINE_PORT", "")
    token = os.environ.get("TALLY_ENGINE_TOKEN", "")
    if not host or not port or not token:
        sys.exit("stub engine: TALLY_ENGINE_HOST, TALLY_ENGINE_PORT and TALLY_ENGINE_TOKEN must be set")
    if not ipaddress.ip_address(host).is_loopback:
        sys.exit(f"stub engine: refusing to listen on {host}, which is not a loopback address")
    return host, int(port), token


HOST, PORT, TOKEN = read_settings()
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


class Handler(BaseHTTPRequestHandler):
    server_version = "TallyStubEngine/0.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("stub engine: " + (fmt % args) + "\n")

    def _cors(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _guard(self):
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            self._send(421, {"error": "wrong host"})
            return False
        supplied = self.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied.encode(), f"Bearer {TOKEN}".encode()):
            self._send(401, {"error": "missing or wrong token"})
            return False
        return True

    def do_OPTIONS(self):
        # A CORS preflight carries no token, so it only learns what is allowed.
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            self._send(421, {"error": "wrong host"})
            return
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self):
        if not self._guard():
            return
        url = urlsplit(self.path)
        if url.path == "/health":
            self._send(200, {"status": "ok", "engine": "stub"})
        elif url.path == "/slow":
            seconds = float(parse_qs(url.query).get("seconds", ["30"])[0])
            time.sleep(seconds)
            self._send(200, {"status": "done", "seconds": seconds})
        elif url.path == "/crash":
            os._exit(3)
        else:
            self._send(404, {"error": "not found"})


def exit_when_stdin_closes():
    # The shell holds our stdin open. When it closes, the shell has gone,
    # even if it was killed too hard to stop us itself.
    try:
        while sys.stdin.buffer.read(4096):
            pass
    finally:
        os._exit(0)


def main():
    threading.Thread(target=exit_when_stdin_closes, daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    sys.stderr.write(f"stub engine: listening on {HOST}:{PORT}\n")
    server.serve_forever()


if __name__ == "__main__":
    main()
