"""Provider adapters with explicit retries, budget reservations, and safe errors."""

import json
import re
import time
from decimal import Decimal
from pathlib import Path
from threading import Lock

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from cot_research.config import ConfigurationError, Settings, load_settings
from cot_research.llm.budget import BudgetExceeded, BudgetLedger


class GatewayError(RuntimeError):
    pass


class LLMGateway:
    def __init__(
        self, settings: Settings, config: dict, ledger: BudgetLedger, client=None
    ):
        self.settings, self.config, self.ledger = settings, config, ledger
        self.model_lock, self.observed_model = Lock(), None
        if (settings.provider, settings.model) != (config["provider"], config["model"]):
            raise ConfigurationError(
                "Selected provider/model differs from experiment configuration."
            )
        if settings.thinking != config.get("thinking", "disabled"):
            raise ConfigurationError(
                "Selected reasoning mode differs from the experiment configuration."
            )
        if (config.get("pricing_provider"), config.get("pricing_model")) != (
            settings.provider,
            settings.model,
        ):
            raise ConfigurationError(
                "Model-specific pricing must match the selected provider/model."
            )
        if ledger.limit > min(
            settings.budget, Decimal(config["authorized_budget_usd"])
        ):
            raise ConfigurationError(
                "Ledger limit exceeds the environment or recorded authorization."
            )
        if settings.provider == "openai" and "input_usd_per_million" not in config:
            raise ConfigurationError("Record OpenAI model-specific pricing before use.")
        self.client = client or OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            max_retries=0,
            timeout=config["request_timeout_seconds"],
        )

    def complete(
        self,
        messages: list[dict],
        tools: list[dict] | None,
        label: str,
        force_tool: bool = False,
    ) -> dict:
        if not self.settings.paid_enabled or self.settings.budget <= 0:
            raise BudgetExceeded("Paid calls are disabled by configuration.")
        if not self.settings.api_key:
            raise ConfigurationError("Selected provider API key is missing.")
        request = {
            "model": self.settings.model,
            "messages": messages,
            "max_tokens": self.config["max_output_tokens"],
            "temperature": self.config["temperature"],
            "response_format": {"type": "json_object"},
        }
        if self.settings.provider == "deepseek":
            request["extra_body"] = {"thinking": {"type": "disabled"}}
        if tools:
            request["tools"] = tools
            if force_tool:
                request["tool_choice"] = {
                    "type": "function",
                    "function": {"name": "calculate"},
                }
        # UTF-8 byte count plus generous message framing bounds token count, unlike characters/4.
        bound = len(json.dumps(request, ensure_ascii=False).encode()) + 1024
        for attempt in range(self.config["max_attempts"]):
            reservation = self.ledger.reserve(
                bound, self.config["max_output_tokens"], label
            )
            started = time.monotonic()
            try:
                response = self.client.chat.completions.create(**request)
            except (APITimeoutError, APIConnectionError, httpx.TimeoutException):
                # A timed-out request may have been billed; retain its full reservation.
                if attempt + 1 < self.config["max_attempts"]:
                    time.sleep(1 + attempt)
                    continue
                raise GatewayError(
                    "Provider connection/timeout failure; reservation retained."
                ) from None
            except APIStatusError as exc:
                status = exc.status_code
                if (
                    status in {429, 500, 502, 503, 504}
                    and attempt + 1 < self.config["max_attempts"]
                ):
                    try:
                        delay = float(
                            exc.response.headers.get("retry-after", 1 + attempt)
                        )
                        if not 0 <= delay <= 60:
                            delay = 60 if delay > 60 else 1 + attempt
                    except (TypeError, ValueError):
                        delay = 1 + attempt
                    time.sleep(max(1, delay))
                    continue
                # Report only short identifiers, never raw messages or failed generations.
                body = exc.body if isinstance(exc.body, dict) else {}
                error = body.get("error", body)
                details = []
                if isinstance(error, dict):
                    for name in ("type", "code", "param"):
                        value = error.get(name)
                        if (
                            isinstance(value, str)
                            and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value)
                            and self.settings.api_key not in value
                        ):
                            details.append(f"{name}={value}")
                diagnostic = f" ({', '.join(details)})" if details else ""
                raise GatewayError(
                    f"Provider HTTP {status}{diagnostic}; reservation retained; response body omitted."
                ) from None
            usage = response.usage
            cost = self.ledger.settle(
                reservation,
                usage.prompt_tokens if usage else None,
                usage.completion_tokens if usage else None,
            )
            with self.model_lock:
                if self.observed_model is None:
                    self.observed_model = response.model
                elif response.model != self.observed_model:
                    raise GatewayError(
                        "Provider model identifier changed; stop and inspect the batch."
                    )
            if not response.choices:
                raise GatewayError("Provider returned no choice; usage recorded.")
            choice = response.choices[0]
            # Do not persist provider reasoning_content or unrestricted SDK dumps.
            message = {"role": "assistant", "content": choice.message.content}
            if choice.message.tool_calls:
                message["tool_calls"] = [
                    {
                        "id": t.id,
                        "type": "function",
                        "function": {
                            "name": t.function.name,
                            "arguments": t.function.arguments,
                        },
                    }
                    for t in choice.message.tool_calls
                ]
            result = {
                "message": message,
                "provider_model": response.model,
                "finish_reason": choice.finish_reason,
                "latency_seconds": time.monotonic() - started,
                "estimated_upper_cost_usd": str(cost),
                "prompt_tokens": usage.prompt_tokens if usage else None,
                "completion_tokens": usage.completion_tokens if usage else None,
            }
            if self.settings.api_key in json.dumps(result):
                raise GatewayError(
                    "Secret detected in provider output; output was not saved."
                )
            return result
        raise GatewayError("Request attempts exhausted.")


def create_gateway(root: Path, config: dict) -> tuple[LLMGateway, BudgetLedger]:
    """Construct the selected provider and its cumulative spending ledger."""
    settings = load_settings(root, require_key=True)
    ledger = BudgetLedger(
        root / "results/budget.json",
        min(settings.budget, Decimal(config["authorized_budget_usd"])),
        Decimal(config["input_usd_per_million"]),
        Decimal(config["output_usd_per_million"]),
    )
    return LLMGateway(settings, config, ledger), ledger
