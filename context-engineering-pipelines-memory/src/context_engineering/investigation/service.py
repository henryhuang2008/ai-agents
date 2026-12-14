"""Loopback HTTP API over a bounded pool of real in-memory SQLite connections."""

import json
import sqlite3
import threading
from collections import deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from queue import Empty, Queue
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from pydantic import Field

from context_engineering.contracts import Contract, NonEmpty


class Scenario(Contract):
    name: NonEmpty
    pool_size: int = Field(default=2, ge=1, le=10)
    release_connections: bool
    warmup_requests: int = Field(default=3, ge=1, le=20)


class CheckoutApplication:
    def __init__(self, scenario: Scenario):
        self.scenario = scenario
        self.lock = threading.Lock()
        self.pool: Queue = Queue(maxsize=scenario.pool_size)
        self.connections = [sqlite3.connect(":memory:", check_same_thread=False) for _ in range(scenario.pool_size)]
        for connection in self.connections:
            self.pool.put_nowait(connection)
        self.logs = deque(maxlen=100)
        self.timeouts = 0
        self.requests = 0

    def checkout(self) -> tuple[int, dict]:
        with self.lock:
            self.requests += 1
            try:
                connection = self.pool.get_nowait()
            except Empty:
                self.timeouts += 1
                self.logs.append({"event": "checkout_failed", "error_code": "POOL_TIMEOUT"})
                return 503, {"error": "POOL_TIMEOUT"}
            try:
                value = connection.execute("SELECT 1").fetchone()[0]
                self.logs.append({"event": "checkout_ok", "connection_returned": self.scenario.release_connections})
                return 200, {"checkout": "ok", "database_probe": value}
            finally:
                if self.scenario.release_connections:
                    self.pool.put_nowait(connection)

    def diagnostic(self, name: str) -> dict:
        with self.lock:
            if name == "configuration":
                return {
                    "service": "checkout", "database": "sqlite-memory-demo",
                    "pool_size": self.scenario.pool_size,
                    "release_connections": self.scenario.release_connections,
                }
            if name == "connections":
                available = self.pool.qsize()
                return {
                    "pool_size": self.scenario.pool_size, "available_connections": available,
                    "active_connections": self.scenario.pool_size - available,
                    "timed_out_requests": self.timeouts, "total_requests": self.requests,
                }
            if name == "logs":
                return {"service": "checkout", "entries": list(self.logs)}
        raise KeyError(name)

    def close(self) -> None:
        for connection in self.connections:
            connection.close()


class IncidentHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, application: CheckoutApplication):
        self.application = application
        super().__init__(("127.0.0.1", 0), IncidentHandler)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"


class IncidentHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self, status: int, payload: dict) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self) -> None:
        if self.path != "/checkout":
            self.respond(404, {"error": "not_found"})
            return
        status, payload = self.server.application.checkout()
        self.respond(status, payload)

    def do_GET(self) -> None:
        routes = {
            "/diagnostics/configuration": "configuration",
            "/diagnostics/connections": "connections", "/diagnostics/logs": "logs",
        }
        if self.path not in routes:
            self.respond(404, {"error": "not_found"})
            return
        self.respond(200, self.server.application.diagnostic(routes[self.path]))


@contextmanager
def run_incident_service(scenario: Scenario):
    application = CheckoutApplication(scenario)
    server = IncidentHTTPServer(application)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for _ in range(scenario.warmup_requests):
            request = Request(server.base_url + "/checkout", method="POST", data=b"")
            try:
                with urlopen(request, timeout=5) as response:
                    response.read()
            except HTTPError as error:
                if error.code != 503:
                    raise
                error.read()
                error.close()
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        application.close()


def load_scenario(name: str) -> Scenario:
    if name not in {"leaky", "healthy"}:
        raise ValueError("scenario must be leaky or healthy")
    resource = files("context_engineering.data").joinpath("incident_scenarios", f"{name}.json")
    return Scenario.model_validate_json(resource.read_text(encoding="utf-8"))
