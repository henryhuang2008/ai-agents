import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    mode: str = "live"
    deepseek_api_key: str = field(default="", repr=False)
    request_timeout_seconds: float = 30.0
    max_model_calls: int = 4
    max_tool_calls: int = 4

    @classmethod
    def from_env(cls) -> "Settings":
        mode = os.getenv("GUARDRAILS_MODE", "live").strip().lower()
        return cls(
            mode=mode,
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            request_timeout_seconds=float(os.getenv("GUARDRAILS_REQUEST_TIMEOUT_SECONDS", "30")),
            max_model_calls=int(os.getenv("GUARDRAILS_MAX_MODEL_CALLS", "4")),
            max_tool_calls=int(os.getenv("GUARDRAILS_MAX_TOOL_CALLS", "4")),
        )

    def validate(self) -> None:
        if self.mode != "live":
            raise ValueError("GUARDRAILS_MODE must be 'live'")
        if self.request_timeout_seconds <= 0:
            raise ValueError("Request timeout must be positive")
        if self.max_model_calls < 1 or self.max_tool_calls < 1:
            raise ValueError("Call budgets must be positive")
        if not self.deepseek_api_key:
            raise ValueError("DEEPSEEK_API_KEY is required")
