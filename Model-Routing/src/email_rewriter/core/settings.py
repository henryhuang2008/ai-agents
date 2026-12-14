"""Read YAML settings and provider credentials."""

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ConfigurationError(ValueError):
    """An invalid setting that can be reported without disclosing its value."""


@dataclass(frozen=True)
class Deployment:
    name: str
    id: str | None
    model: str
    key_env: str | None
    params: dict[str, object]
    info: dict[str, object]


@dataclass(frozen=True)
class Settings:
    alias: str
    deployments: tuple[Deployment, ...]
    fallbacks: dict[str, list[str]]
    router_options: dict[str, object]
    email_placeholder: str
    phone_placeholder: str


@dataclass(frozen=True)
class ProviderKeys:
    values: dict[str, str] = field(repr=False)
    missing: tuple[str, ...]


def _section(data: dict[str, object], name: str) -> dict[str, object]:
    section = data.get(name)
    if not isinstance(section, dict):
        raise ConfigurationError(f"config.yaml needs a {name} section.")
    return section


def _read_deployments(entries: object) -> tuple[Deployment, ...]:
    if not isinstance(entries, list) or not entries:
        raise ConfigurationError("model_list must contain at least one deployment.")

    deployments: list[Deployment] = []
    ids: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ConfigurationError(f"model_list entry {index} must be a mapping.")
        params = _section(entry, "litellm_params")
        info = entry.get("model_info", {})
        if not isinstance(info, dict):
            raise ConfigurationError(
                f"model_info in model_list entry {index} must be a mapping."
            )
        name, deployment_id = entry.get("model_name"), info.get("id")
        model, key_ref = params.get("model"), params.get("api_key")
        if not isinstance(name, str) or not name.strip():
            raise ConfigurationError(f"Set model_name in model_list entry {index}.")
        if deployment_id is not None:
            if (
                not isinstance(deployment_id, str)
                or not deployment_id.strip()
                or deployment_id in ids
            ):
                raise ConfigurationError(
                    "Configured model_info.id values must be unique strings."
                )
            ids.add(deployment_id)
        if not isinstance(model, str) or not model.strip():
            raise ConfigurationError(
                f"Set litellm_params.model in model_list entry {index}."
            )

        key_env = None
        if key_ref is not None:
            reference = (
                re.fullmatch(r"os\.environ/([A-Za-z_][A-Za-z0-9_]*)", key_ref)
                if isinstance(key_ref, str)
                else None
            )
            if reference is None:
                raise ConfigurationError(
                    "Use os.environ/VARIABLE for a model's api_key."
                )
            key_env = reference[1]
        deployments.append(
            Deployment(name, deployment_id, model, key_env, params, info)
        )
    return tuple(deployments)


def _read_fallbacks(entries: object, aliases: set[str]) -> dict[str, list[str]]:
    if not isinstance(entries, list):
        raise ConfigurationError("router_settings.fallbacks must be a list.")

    fallbacks: dict[str, list[str]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or len(entry) != 1:
            raise ConfigurationError(
                "Each fallback must map one alias to a list of aliases."
            )
        source, targets = next(iter(entry.items()))
        if not isinstance(source, str) or source not in aliases or source in fallbacks:
            raise ConfigurationError(
                "Each fallback source must be a unique model_list alias."
            )
        if not isinstance(targets, list) or not all(
            isinstance(target, str) and target in aliases and target != source
            for target in targets
        ):
            raise ConfigurationError(
                "Fallback targets must reference other model_list aliases."
            )
        fallbacks[source] = targets
    return fallbacks


def _placeholder(redaction: dict[str, object], name: str) -> str:
    value = redaction.get(name)
    if not isinstance(value, str) or not re.fullmatch(r"\[[A-Z_]+\]", value):
        raise ConfigurationError(f"redaction.{name} must look like [PLACEHOLDER].")
    return value


def load_settings(path: Path) -> Settings:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigurationError("Could not read config.yaml as YAML.") from exc

    if not isinstance(data, dict):
        raise ConfigurationError("config.yaml must contain a mapping.")

    alias = data.get("alias")
    if not isinstance(alias, str) or not alias.strip():
        raise ConfigurationError("config.yaml needs a valid model alias.")

    deployments = _read_deployments(data.get("model_list"))
    aliases = {deployment.name for deployment in deployments}
    if alias not in aliases:
        raise ConfigurationError("The configured alias must appear in model_list.")

    routing = _section(data, "router_settings").copy()
    fallbacks = _read_fallbacks(routing.pop("fallbacks", []), aliases)
    redaction = _section(data, "redaction")

    if not isinstance(routing.get("cache_responses", False), bool):
        raise ConfigurationError(
            "router_settings.cache_responses must be true or false."
        )

    timeout = routing.get("timeout")
    if (
        not isinstance(timeout, (int, float))
        or isinstance(timeout, bool)
        or not math.isfinite(timeout)
        or timeout <= 0
    ):
        raise ConfigurationError("router_settings.timeout must be positive and finite.")

    retries = routing.get("num_retries")
    if not isinstance(retries, int) or isinstance(retries, bool) or retries < 0:
        raise ConfigurationError(
            "router_settings.num_retries must be a nonnegative integer."
        )

    email_placeholder = _placeholder(redaction, "email_placeholder")
    phone_placeholder = _placeholder(redaction, "phone_placeholder")
    if email_placeholder == phone_placeholder:
        raise ConfigurationError("Email and phone placeholders must be distinct.")

    return Settings(
        alias=alias,
        deployments=deployments,
        fallbacks=fallbacks,
        router_options=routing,
        email_placeholder=email_placeholder,
        phone_placeholder=phone_placeholder,
    )


def load_keys(settings: Settings) -> ProviderKeys:
    key_names = dict.fromkeys(
        d.key_env for d in settings.deployments if d.key_env is not None
    )
    values = {
        name: value for name in key_names if (value := os.getenv(name, "").strip())
    }
    primary = [d for d in settings.deployments if d.name == settings.alias]
    if not any(d.key_env is None or d.key_env in values for d in primary):
        names = " or ".join(
            sorted({d.key_env for d in primary if d.key_env is not None})
        )
        raise ConfigurationError(f"Set {names} to run the rewriter.")

    missing = tuple(name for name in key_names if name not in values)
    return ProviderKeys(values, missing)
