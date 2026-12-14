"""Load local YAML, validate placeholders, and fingerprint original template bytes."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from string import Formatter
from typing import Literal, Mapping

import yaml
from pydantic import Field, model_validator

from context_engineering.contracts import Contract, Identifier, NonEmpty, PromptReference


class PromptDefinition(Contract):
    name: Identifier
    version: str
    role: Literal["system", "user"] = "system"
    required_variables: list[Identifier] = Field(default_factory=list)
    template: NonEmpty
    output_contract: NonEmpty | None = None

    @model_validator(mode="after")
    def validate_placeholders(self) -> "PromptDefinition":
        # Reuse reference validation for the version format.
        PromptReference(name=self.name, version=self.version, content_hash="0" * 64)
        found = set()
        for _, field, spec, conversion in Formatter().parse(self.template):
            if field is None:
                continue
            if not field.isidentifier() or spec or conversion:
                raise ValueError("only plain named prompt variables are allowed")
            found.add(field)
        if len(set(self.required_variables)) != len(self.required_variables):
            raise ValueError("required_variables cannot contain duplicates")
        if found != set(self.required_variables):
            raise ValueError("declared variables must exactly match template placeholders")
        return self


@dataclass(frozen=True)
class LoadedPrompt:
    definition: PromptDefinition
    reference: PromptReference
    source_bytes: bytes = b""

    def render(self, variables: Mapping[str, str]) -> str:
        if set(variables) != set(self.definition.required_variables):
            raise ValueError("render variables must exactly match the prompt's required_variables")
        if not all(isinstance(value, str) for value in variables.values()):
            raise ValueError("prompt variable values must be strings")
        return self.definition.template.format_map(variables)


def load_prompt(path: Path) -> LoadedPrompt:
    return load_prompt_bytes(path.read_bytes())


def load_prompt_bytes(raw: bytes) -> LoadedPrompt:
    definition = PromptDefinition.model_validate(yaml.safe_load(raw))
    reference = PromptReference(
        name=definition.name, version=definition.version, content_hash=sha256(raw).hexdigest(),
    )
    return LoadedPrompt(definition=definition, reference=reference, source_bytes=raw)
