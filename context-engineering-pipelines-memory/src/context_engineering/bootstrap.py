"""Load and validate settings, model configuration, and prompts offline."""

from dataclasses import dataclass

from context_engineering.config import Settings
from context_engineering.llm.contracts import ModelConfiguration
from context_engineering.prompts.loader import LoadedPrompt, load_prompt

BASELINE_PROMPTS = (
    "incident_agent", "conversation_summary", "memory_extractor", "incident_report",
)


@dataclass(frozen=True)
class Foundation:
    settings: Settings
    model_configuration: ModelConfiguration
    prompts: dict[str, LoadedPrompt]


def prepare_foundation(settings: Settings | None = None) -> Foundation:
    settings = settings if settings is not None else Settings()
    if settings.prompt_release_id:
        from context_engineering.prompts.releases import ReleaseRegistry
        prompts = ReleaseRegistry(settings.prompt_manifest_dir, settings.prompt_release_dir).load(settings.prompt_release_id)
        return Foundation(settings, ModelConfiguration(
            model=settings.deepseek_model, base_url=settings.deepseek_base_url,
            thinking=settings.deepseek_thinking, max_output_tokens=settings.deepseek_max_output_tokens,
        ), prompts)
    prompts = {}
    for name in BASELINE_PROMPTS:
        prompt = load_prompt(settings.prompt_dir / f"{name}.yaml")
        if prompt.definition.name != name:
            raise ValueError(f"prompt name does not match filename: {name}")
        prompts[name] = prompt
    return Foundation(
        settings=settings,
        model_configuration=ModelConfiguration(
            model=settings.deepseek_model,
            base_url=settings.deepseek_base_url,
            thinking=settings.deepseek_thinking,
            max_output_tokens=settings.deepseek_max_output_tokens,
        ),
        prompts=prompts,
    )
