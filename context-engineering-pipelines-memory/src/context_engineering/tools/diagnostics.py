"""A fixed loopback diagnostic allowlist: the model cannot supply URLs or SQL."""

import json
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from pydantic import Field

from context_engineering.contracts import Contract


class NoArguments(Contract):
    pass


class LogArguments(Contract):
    limit: int = Field(default=10, ge=1, le=50, strict=True)


class ToolDispatchError(RuntimeError):
    pass


class Diagnostics:
    REQUIRED = {"read_configuration", "read_connections", "read_logs"}
    ROUTES = {
        "read_configuration": ("configuration", NoArguments),
        "read_connections": ("connections", NoArguments),
        "read_logs": ("logs", LogArguments),
    }

    def __init__(self, base_url: str, *, target_id: str = "checkout_demo"):
        parsed = urlsplit(base_url)
        if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or not parsed.port
                or parsed.username or parsed.password or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment):
            raise ValueError("incident diagnostics require a loopback service root URL")
        self.base_url = base_url.rstrip("/")
        self.target_id = target_id
        self.opener = build_opener(ProxyHandler({}))

    def definitions(self) -> list[dict]:
        descriptions = {
            "read_configuration": "Read the checkout service database/pool configuration.",
            "read_connections": "Read current pool occupancy and timeout counters.",
            "read_logs": "Read bounded recent checkout diagnostic log entries.",
        }
        return [
            {"type": "function", "function": {
                "name": name, "description": descriptions[name], "parameters": schema.model_json_schema(),
            }} for name, (_, schema) in self.ROUTES.items()
        ]

    def execute(self, name: str, arguments: dict) -> dict:
        self.validate(name, arguments)
        route, schema = self.ROUTES[name]
        args = schema.model_validate(arguments)
        return self._read(route, args, name)

    def validate(self, name, arguments):
        if name not in self.ROUTES:
            raise ToolDispatchError("unknown diagnostic tool; no action executed")
        route, schema = self.ROUTES[name]
        schema.model_validate(arguments)

    def _read(self, route, args, name):
        try:
            with self.opener.open(self.base_url + "/diagnostics/" + route, timeout=5) as response:
                if response.status != 200 or response.geturl() != self.base_url + "/diagnostics/" + route:
                    raise ToolDispatchError("unexpected diagnostic HTTP response")
                raw = response.read(65537)
            if len(raw) > 65536:
                raise ToolDispatchError("diagnostic response exceeded size limit")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("expected an object")
        except ToolDispatchError:
            raise
        except Exception:
            raise ToolDispatchError("local diagnostic request failed; no result accepted") from None
        if name == "read_logs":
            result["entries"] = result["entries"][-args.limit:]
        return result
