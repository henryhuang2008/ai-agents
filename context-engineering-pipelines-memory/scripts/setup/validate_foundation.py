"""Validate Stage 1 locally. No API requests or database connections are made."""

from context_engineering.bootstrap import prepare_foundation


def main() -> None:
    foundation = prepare_foundation()
    print("Stage 1 configuration and baseline prompts are valid.")
    print(f"Model: {foundation.model_configuration.model}")
    print(f"Thinking: {foundation.model_configuration.thinking}")
    for name, prompt in foundation.prompts.items():
        print(f"Prompt: {name} {prompt.reference.version} {prompt.reference.content_hash}")
    print("No LLM client, workflow execution, or database connection was started.")


if __name__ == "__main__":
    main()
