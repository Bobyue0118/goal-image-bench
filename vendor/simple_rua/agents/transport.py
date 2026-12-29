"""Per-run generation relay. Measure provider requests, never MCP processing."""
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
from threading import Thread
import time
from urllib.parse import urlsplit

from .base import ModelRequest


def requests(trace, agent):
    with (trace / f"{agent}-provider.jsonl").open() as stream:
        for line in stream:
            yield ModelRequest(**json.loads(line))


@contextmanager
def relay(agent, base, prepare, auth_header):
    target = urlsplit(base)
    local = target.scheme == "http" and target.hostname in ("127.0.0.1", "localhost", "::1")
    if not (local or target.scheme == "https") or not target.hostname or target.username or target.query or target.fragment:
        raise ValueError("Use HTTPS or a loopback provider endpoint")
    token = secrets.token_hex(24)
    secret = "Bearer " + token if auth_header == "Authorization" else token
    evidence = getattr(agent, "evaluation", None)
    errors = []
    v1 = evidence and evidence.v1
    on_start = getattr(agent, "provider_start", None) if v1 else None
    on_chunk = getattr(agent, "provider_chunk", None) if v1 else None
    on_end = getattr(agent, "provider_end", None) if v1 else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.headers.get(auth_header) != secret:
                self.send_error(403)
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                headers = prepare(self.path, body)
                payload = json.dumps(body).encode()
                remote = (HTTPConnection if local else HTTPSConnection)(target.hostname, target.port, timeout=90)
                try:
                    if evidence and not v1:
                        evidence.begin_request()
                    start = time.monotonic_ns()
                    request_id = f"request-{start}"
                    if on_start:
                        on_start(request_id, start, body)
                    remote.request("POST", target.path.rstrip("/") + self.path, payload,
                                   {"Content-Type": "application/json", **headers})
                    with remote.getresponse() as response:
                        self.send_response(response.status)
                        self.send_header("Content-Type", response.headers["Content-Type"])
                        self.end_headers()
                        while data := response.read1(65536):
                            at = time.monotonic_ns()
                            self.wfile.write(data)
                            if on_chunk:
                                on_chunk(request_id, at, data)
                        end = time.monotonic_ns()
                        usage = on_end(request_id, end, response.status) if on_end else None
                    row = dict(id=request_id, start_ns=start, end_ns=end,
                               status="completed" if response.status == 200 else "failed",
                               model=agent.model, timing_source="provider.http")
                    if usage:
                        row["usage"] = usage
                    print(json.dumps(row), file=stream, flush=True)
                    if evidence and not v1:
                        evidence.end_request(ModelRequest(**row))
                finally:
                    remote.close()
            except Exception as exc:
                if v1:
                    evidence.fail(f"Provider relay failed: {type(exc).__name__}")
                errors.append(exc)
                self.send_error(502)

    with ((agent.out / f"trace/{agent.name}-provider.jsonl").open("x") as stream,
          ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server):
        # A client can start its next attempt before the old HTTP tail is drained.
        # Keep the receiver and file alive until all writers have left.
        server.daemon_threads = False
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", token
        finally:
            server.shutdown()
            thread.join()
            server.server_close()
            if errors:
                raise RuntimeError("Generation relay failed") from errors[0]
