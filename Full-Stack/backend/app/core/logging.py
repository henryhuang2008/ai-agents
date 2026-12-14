import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)


class JsonFormatter(logging.Formatter):
    def __init__(self, secrets: tuple[str, ...] = ()) -> None:
        super().__init__()
        self.secrets = secrets

    def format(self, record: logging.LogRecord) -> str:
        message = record.getMessage()
        for secret in self.secrets:
            if secret:
                message = message.replace(secret, "[redacted]")
        message = re.sub(r"(?i)(bearer\s+)[^\s,;]+", r"\1[redacted]", message)
        message = re.sub(
            r"(?i)((?:password|api[_-]?key|cookie|x-csrf-token)\s*[=:]\s*)[^\s,;]+",
            r"\1[redacted]",
            message,
        )
        return json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": message,
                "request_id": request_id_context.get(),
            }
        )


def configure_logging() -> None:
    from app.core.config import get_settings

    settings = get_settings()
    handler = logging.StreamHandler()
    values = (
        settings.app_secret_key,
        settings.database_url,
        settings.redis_url,
        settings.deepseek_api_key,
        settings.openai_api_key,
        settings.langsmith_api_key,
        settings.demo_password,
    )
    handler.setFormatter(JsonFormatter(tuple(value.get_secret_value() for value in values)))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
