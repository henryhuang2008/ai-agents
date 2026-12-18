from dataclasses import dataclass, field
from pathlib import Path
import os


@dataclass(frozen=True)
class OfflineSettings:
    ingestion_dsn: str = field(repr=False)
    catalog_dsn: str = field(repr=False)
    bailian_api_key: str = field(repr=False)
    bailian_base_url: str
    bailian_region: str
    bailian_workspace_id: str
    embedding_model: str
    embedding_dimensions: int

    @classmethod
    def from_environment(cls) -> "OfflineSettings":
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
            ingestion_dsn=os.getenv("OFFLINE_INGEST_DSN", ""),
            catalog_dsn=os.getenv("OFFLINE_CATALOG_DSN", ""),
            bailian_api_key=os.getenv("DASHSCOPE_API_KEY", ""),
            bailian_base_url=os.getenv("BAILIAN_BASE_URL", ""),
            bailian_region=os.getenv("BAILIAN_REGION", ""),
            bailian_workspace_id=os.getenv("BAILIAN_WORKSPACE_ID", ""),
            embedding_model=os.getenv("BAILIAN_EMBEDDING_MODEL", "text-embedding-v4"),
            embedding_dimensions=dimensions,
        )
