from dataclasses import dataclass, field
from pathlib import Path
import os


PROFILE_DSN_VARIABLES = {
    "sales": "ONLINE_SALES_DSN",
    "delivery": "ONLINE_DELIVERY_DSN",
}


@dataclass(frozen=True)
class OnlineSettings:
    profile: str
    query_dsn: str = field(repr=False)
    deepseek_api_key: str = field(repr=False)
    deepseek_base_url: str
    deepseek_model: str
    bailian_api_key: str = field(repr=False)
    bailian_base_url: str
    bailian_region: str
    bailian_workspace_id: str
    embedding_model: str
    embedding_dimensions: int

    @classmethod
    def from_environment(cls, profile: str) -> "OnlineSettings":
        if profile not in PROFILE_DSN_VARIABLES:
            raise ValueError(f"Unknown access profile: {profile}")

        env_file = Path(__file__).with_name(".env")
        if env_file.is_file():
            from dotenv import load_dotenv

            load_dotenv(env_file, override=False)

        try:
            dimensions = int(os.getenv("BAILIAN_EMBEDDING_DIMENSIONS", "1024"))
        except ValueError:
            raise ValueError("BAILIAN_EMBEDDING_DIMENSIONS must be a positive integer") from None
        if dimensions <= 0:
            raise ValueError("BAILIAN_EMBEDDING_DIMENSIONS must be a positive integer")

        return cls(
            profile=profile,
            query_dsn=os.getenv(PROFILE_DSN_VARIABLES[profile], ""),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
            bailian_api_key=os.getenv("DASHSCOPE_API_KEY", ""),
            bailian_base_url=os.getenv("BAILIAN_BASE_URL", ""),
            bailian_region=os.getenv("BAILIAN_REGION", ""),
            bailian_workspace_id=os.getenv("BAILIAN_WORKSPACE_ID", ""),
            embedding_model=os.getenv("BAILIAN_EMBEDDING_MODEL", "text-embedding-v4"),
            embedding_dimensions=dimensions,
        )
