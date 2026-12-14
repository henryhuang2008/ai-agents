"""OpenAI SDK transport with bounded JSON repair, retries, and usage reporting."""

import json
import time
from collections.abc import Callable
from typing import Any, Protocol

from openai import APIConnectionError, APIStatusError, OpenAI
from pydantic import BaseModel, ValidationError

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.config import ModelRole, ModelRoute, Settings

PROVIDER_BASE_URLS: dict[ModelRoute, str] = {
    "deepseek": "https://api.deepseek.com/v1",
    "openai": "https://api.openai.com/v1",
}


class GatewayError(RuntimeError):
    pass


class StructuredModel(Protocol):
    @property
    def route(self) -> str: ...

    @property
    def model_id(self) -> str: ...

    def generate[T: BaseModel](
        self, schema: type[T], *, system: str, user: str, budget: RunBudget, role: str
    ) -> T: ...


class Gateway:
    def __init__(
        self,
        settings: Settings,
        role: ModelRole,
        client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.route, self.model_id, key = settings.resolve(role)
        self.settings = settings
        self.sleep = sleep
        self.client = (
            client
            if client is not None
            else OpenAI(
                base_url=PROVIDER_BASE_URLS[self.route],
                api_key=key.get_secret_value(),
                max_retries=0,
                timeout=settings.llm_request_timeout_seconds,
            )
        )
        self.usage: list[dict[str, Any]] = []

    def generate[T: BaseModel](
        self, schema: type[T], *, system: str, user: str, budget: RunBudget, role: str
    ) -> T:
        if len(user) + len(system) > self.settings.agent_max_context_chars:
            raise GatewayError("context_limit")
        messages = [
            {
                "role": "system",
                "content": system + "\nReturn only a JSON object matching "
                "this schema. Do not include private reasoning.\n"
                + json.dumps(schema.model_json_schema()),
            },
            {"role": "user", "content": user},
        ]
        repaired = False
        retries = 0
        while True:
            if (
                sum(len(message["content"]) for message in messages)
                > self.settings.agent_max_context_chars
            ):
                raise GatewayError("context_limit")
            budget.model(role)
            started = budget.clock()
            record: dict[str, Any] = {
                "role": role,
                "provider": self.route,
                "model": self.model_id,
                "repair": repaired,
                "status": "error",
            }
            self.usage.append(record)
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model_id,
                    "messages": messages,
                    "response_format": {"type": "json_object"},
                    "timeout": min(
                        self.settings.llm_request_timeout_seconds, budget.remaining(role)
                    ),
                }
                kwargs["max_completion_tokens" if self.route == "openai" else "max_tokens"] = 4096
                response = self.client.chat.completions.create(**kwargs)
            except Exception as exc:
                transient = isinstance(exc, (APIConnectionError, TimeoutError)) or (
                    isinstance(exc, APIStatusError)
                    and (exc.status_code in {408, 409, 429} or exc.status_code >= 500)
                )
                record["latency_seconds"] = round(budget.clock() - started, 4)
                if not transient or retries >= self.settings.llm_max_retries:
                    raise GatewayError(
                        f"Provider request failed for {self.route}; check credentials/model."
                    ) from None
                delay = min(2**retries, 8)
                if delay >= budget.remaining(role):
                    raise GatewayError("Insufficient time for a provider retry") from None
                retries += 1
                self.sleep(delay)
                continue
            record.update(status="received", latency_seconds=round(budget.clock() - started, 4))
            if response.usage:
                record["tokens"] = {
                    "input": response.usage.prompt_tokens,
                    "output": response.usage.completion_tokens,
                    "total": response.usage.total_tokens,
                }
            budget.check(finalizing=role == "writer")
            try:
                content = response.choices[0].message.content or ""
                if content.strip().startswith("```"):
                    content = "\n".join(content.strip().splitlines()[1:-1])
                result = schema.model_validate_json(content)
                record["status"] = "valid"
                return result
            except (ValidationError, ValueError, IndexError, TypeError) as exc:
                if repaired:
                    raise GatewayError("Invalid structured output after one repair") from None
                issues = (
                    [{"path": list(item["loc"]), "type": item["type"]} for item in exc.errors()]
                    if isinstance(exc, ValidationError)
                    else []
                )
                messages.append(
                    {
                        "role": "user",
                        "content": "The previous response was invalid. "
                        "Return complete corrected JSON using the original request and schema. "
                        "Validation paths (input omitted): " + json.dumps(issues),
                    }
                )
                repaired = True
