import time

from openai import OpenAI

from support_assistant.config.settings import Settings


class DeepSeekClient:
    def __init__(self, settings: Settings, timeout_seconds: float = 30.0, max_retries: int = 2):
        settings.require_deepseek()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.model = settings.deepseek_model
        self.client = OpenAI(
            api_key=settings.deepseek_api_key.get_secret_value(),
            base_url=settings.deepseek_base_url,
            timeout=timeout_seconds,
            max_retries=0,
        )

    def generate(self, messages: list[dict[str, str]]) -> dict:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                )
                choice = response.choices[0]
                usage = getattr(response, "usage", None)
                return {
                    "content": choice.message.content or "",
                    "model": response.model,
                    "usage": {
                        "prompt_tokens": getattr(usage, "prompt_tokens", None),
                        "completion_tokens": getattr(usage, "completion_tokens", None),
                        "total_tokens": getattr(usage, "total_tokens", None),
                    },
                }
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0.05 * (2**attempt))
        raise RuntimeError(f"DeepSeek generation failed after retries: {type(last_error).__name__}")
