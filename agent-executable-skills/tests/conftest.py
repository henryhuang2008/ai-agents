"""Own real test-server subprocesses; never start/stop a user's shared service."""

import asyncio
import os
from pathlib import Path
import socket
import subprocess
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


class TestService:
    def __init__(self, directory, *, data_dir=None):
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}/sse"
        self.log_path = directory / "service.log"
        self.log = self.log_path.open("w", encoding="utf-8")
        interpreter = ROOT / "mcp/.venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not interpreter.exists():
            self.log.close()
            pytest.fail("Install the service environment first: uv sync --project mcp --locked")
        command = [str(interpreter), "-m", "business_data_mcp.server", "--port", str(self.port)]
        if data_dir is not None:
            command.extend(["--data-dir", str(data_dir)])
        self.process = subprocess.Popen(
            command, cwd=ROOT, stdout=self.log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

    async def wait_ready(self):
        from business_skill_runner.mcp_client import MCPClientError, connect_business_data

        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("Test service exited: " + self.log_path.read_text(encoding="utf-8"))
            try:
                async with connect_business_data(self.url, "DEMO-CO", connect_timeout=.3, request_timeout=1, sse_read_timeout=2):
                    return
            except MCPClientError:
                await asyncio.sleep(.1)
        raise RuntimeError("Test service was not ready after 25 seconds.")

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.log.close()


@pytest.fixture(scope="module")
def running_service(tmp_path_factory):
    service = TestService(tmp_path_factory.mktemp("sse-service"))
    try:
        asyncio.run(service.wait_ready())
        yield service
    finally:
        service.stop()


@pytest.fixture
def service_factory(tmp_path):
    services = []

    def start(*, ready=True, data_dir=None):
        directory = tmp_path / f"service-{len(services)}"
        directory.mkdir()
        service = TestService(directory, data_dir=data_dir)
        services.append(service)
        if ready:
            asyncio.run(service.wait_ready())
        return service

    yield start
    for service in services:
        service.stop()
