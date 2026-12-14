"""Publish the current four templates as an immutable local release."""

from context_engineering.config import Settings
from context_engineering.prompts.releases import ReleaseRegistry


def main():
    settings = Settings()
    registry = ReleaseRegistry(settings.prompt_manifest_dir, settings.prompt_release_dir)
    release_id = registry.publish(settings.prompt_dir)
    registry.load(release_id)
    print("Validated prompt release:", release_id)
    print("Set PROMPT_RELEASE_ID to this value to select it for new tasks.")


if __name__ == "__main__":
    main()
