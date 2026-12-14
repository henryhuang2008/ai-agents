"""Use one LiteLLM Router for the primary model and its fallback."""

import logging
import math
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from email_rewriter.core.settings import ProviderKeys, Settings

if TYPE_CHECKING:
    from litellm.router import Router


class ProviderUnavailable(RuntimeError):
    """A provider or router failure with a safe error category for logs."""

    def __init__(self, kind: str) -> None:
        self.kind = kind
        super().__init__("The rewrite provider is unavailable.")


@dataclass(frozen=True)
class RoutedReply:
    text: str
    model: str
    used_fallback: bool
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    cache_hit: bool = False


@dataclass(frozen=True)
class EmailRouter:
    router: "Router"
    settings: Settings

    def complete(self, messages: list[dict[str, str]]) -> RoutedReply:
        import litellm

        try:
            response = self.router.completion(
                model=self.settings.alias, messages=messages
            )
        except Exception as exc:
            raise ProviderUnavailable(type(exc).__name__) from exc

        if not isinstance(response, litellm.ModelResponse):
            raise ProviderUnavailable("UnexpectedResponse")

        metadata = response._hidden_params
        cache_hit = metadata.get("cache_hit") is True
        deployment = next(
            (
                item
                for item in self.settings.deployments
                if item.id is not None and item.id == metadata.get("model_id")
            ),
            None,
        )
        if deployment is not None:
            model = deployment.model
            fallback = deployment.name != self.settings.alias
        else:
            configured_model = metadata.get("litellm_model_name")
            model = (
                configured_model
                if isinstance(configured_model, str)
                else response.model or self.settings.alias
            )
            headers = metadata.get("additional_headers") or {}
            attempts = str(headers.get("x-litellm-attempted-fallbacks", 0))
            fallback = attempts.isdecimal() and int(attempts) > 0

        first_choice = response.choices[0] if response.choices else None
        message = getattr(first_choice, "message", None)
        content = getattr(message, "content", None)
        text = content if isinstance(content, str) else ""

        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "prompt_tokens", None)
        output_tokens = getattr(usage, "completion_tokens", None)
        cost = 0.0 if cache_hit else None
        if not cache_hit and input_tokens is not None and output_tokens is not None:
            try:
                estimate = litellm.completion_cost(
                    completion_response=response, model=model
                )
                if math.isfinite(estimate) and estimate >= 0:
                    cost = estimate
            except Exception:  # noqa: BLE001 - LiteLLM raises plain Exception for unknown prices.
                cost = None

        return RoutedReply(
            text, model, fallback, input_tokens, output_tokens, cost, cache_hit
        )


def build_router(settings: Settings, keys: ProviderKeys) -> EmailRouter:
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm
    from litellm.router import Router

    litellm.suppress_debug_info = True
    litellm.turn_off_message_logging = True
    for name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy"):
        logging.getLogger(name).disabled = True

    active = [
        item
        for item in settings.deployments
        if item.key_env is None or item.key_env in keys.values
    ]
    active_aliases = {item.name for item in active}
    deployments: list[dict[str, object]] = [
        {
            "model_name": item.name,
            "model_info": item.info,
            "litellm_params": (
                item.params | {"api_key": keys.values[item.key_env]}
                if item.key_env is not None
                else item.params
            ),
        }
        for item in active
    ]
    fallbacks = [
        {source: enabled_targets}
        for source, targets in settings.fallbacks.items()
        if source in active_aliases
        and (
            enabled_targets := [
                target for target in targets if target in active_aliases
            ]
        )
    ]

    options = settings.router_options | {
        "model_list": deployments,
        "fallbacks": fallbacks,
    }
    try:
        # LiteLLM validates the YAML options against its Router constructor at runtime.
        router = Router(**options)  # pyright: ignore[reportArgumentType]
    except Exception as exc:
        raise ProviderUnavailable(type(exc).__name__) from exc
    return EmailRouter(router, settings)
