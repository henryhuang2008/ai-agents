import time

from openai import OpenAI

from support_assistant.config.settings import Settings


class BailianClient:
    def __init__(self, settings: Settings, timeout_seconds: float = 30.0, max_retries: int = 2):
        settings.require_bailian()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.model = settings.bailian_embedding_model
        self.client = OpenAI(
            api_key=settings.dashscope_api_key.get_secret_value(),
            base_url=settings.bailian_base_url,
            timeout=timeout_seconds,
            max_retries=0,
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.embeddings.create(model=self.model, input=texts)
                return [item.embedding for item in response.data]
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(0.05 * (2**attempt))
        raise RuntimeError(f"Bailian embedding failed after retries: {type(last_error).__name__}")
