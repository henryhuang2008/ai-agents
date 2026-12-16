from abc import ABC, abstractmethod
from dataclasses import dataclass

import litellm
from openai import APIError

from ..config.settings import Settings


@dataclass
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0


@dataclass
class ModelResult:
    text: str
    usage: ModelUsage


class ModelProviderError(RuntimeError):
    """A model call failed without exposing provider response details."""


class ModelAdapter(ABC):
    model_name: str

    @abstractmethod
    def generate(self, prompt: str) -> ModelResult:
        raise NotImplementedError


class LiteLLMAdapter(ModelAdapter):
    model_name = "deepseek/deepseek-chat"

    def __init__(self, settings: Settings):
        self.settings = settings

    def generate(self, prompt: str) -> ModelResult:
        try:
            response = litellm.completion(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                api_key=self.settings.deepseek_api_key,
                timeout=self.settings.request_timeout_seconds,
                num_retries=0,
                stream=False,
            )
        except APIError as exc:
            raise ModelProviderError("LiteLLM model request failed") from exc
        if not response.choices or not isinstance(response.choices[0].message.content, str):
            raise ModelProviderError("LiteLLM returned an invalid text response")
        usage = response.usage
        return ModelResult(
            response.choices[0].message.content,
            ModelUsage(
                input_tokens=usage.prompt_tokens if usage else 0,
                output_tokens=usage.completion_tokens if usage else 0,
            ),
        )
