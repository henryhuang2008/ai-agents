"""Load the agent's model credentials and MCP endpoint."""

from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().with_name(".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    deepseek_api_key: SecretStr | None = None
    deepseek_model: str = Field(default="deepseek-chat", min_length=1)
    mcp_server_url: HttpUrl = HttpUrl("http://127.0.0.1:8000/mcp/")

    def require_api_key(self) -> SecretStr:
        if self.deepseek_api_key is None or not self.deepseek_api_key.get_secret_value().strip():
            raise ValueError(
                "Set DEEPSEEK_API_KEY in agent/.env or your environment before running the agent."
            )
        return self.deepseek_api_key
