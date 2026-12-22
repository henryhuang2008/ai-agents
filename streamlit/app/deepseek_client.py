import requests

from app.config import DEEPSEEK_ENDPOINT, DEEPSEEK_MODEL
from app.models import ProposalError


class DeepSeekClient:
    def __init__(self, api_key: str, endpoint: str = DEEPSEEK_ENDPOINT, model: str = DEEPSEEK_MODEL):
        self.api_key = api_key
        self.endpoint = endpoint
        self.model = model

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        try:
            response = requests.post(
                self.endpoint,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json={"model": self.model, "messages": messages, "tools": tools, "tool_choice": "auto", "temperature": 0.2},
                timeout=30,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]
        except (requests.RequestException, KeyError, IndexError, ValueError) as exc:
            raise ProposalError("DeepSeek request failed or returned an invalid response") from exc
