"""Server-only configuration with CLI precedence and service-relative data paths."""

import os
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

SERVICE_ROOT = Path(__file__).resolve().parents[2]


class ServiceSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    host: str = "127.0.0.1"
    port: StrictInt = Field(default=8000, ge=1, le=65535)
    data_dir: Path = SERVICE_ROOT / "data/demo"

    @field_validator("host")
    @classmethod
    def nonempty_host(cls, value):
        if not value.strip():
            raise ValueError("MCP_HOST must be nonempty.")
        return value.strip()


def load_service_settings(
    env: Mapping[str, str] | None = None, *, host: str | None = None,
    port: int | None = None, data_dir: str | Path | None = None,
) -> ServiceSettings:
    values = os.environ if env is None else env
    selected_dir = Path(data_dir if data_dir is not None else values.get("MCP_DATA_DIR", "data/demo"))
    if not selected_dir.is_absolute():
        selected_dir = SERVICE_ROOT / selected_dir
    selected_port = port if port is not None else int(values.get("MCP_PORT", "8000"))
    return ServiceSettings(
        host=host if host is not None else values.get("MCP_HOST", "127.0.0.1"),
        port=selected_port, data_dir=selected_dir.resolve(),
    )
