from multi_agent_supervisor.settings import Settings


def main() -> None:
    settings = Settings()
    if (
        settings.deepseek_api_key is None
        or not settings.deepseek_api_key.get_secret_value().strip()
    ):
        print(
            "Offline startup complete. Set DEEPSEEK_API_KEY in .env to enable "
            "optional live DeepSeek checks."
        )
        return

    print(f"Configuration valid for model alias {settings.model_alias!r}.")


if __name__ == "__main__":
    main()
