"""Typed Python defaults and environment-backed provider settings.

Constructing settings makes no network calls. Validate only the provider
requirements for the workflow that is about to run.
"""

from collections.abc import Iterable
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

from graph_rag.models import FileType, IngestionMode, RetrievalMode

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DocumentType = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z][a-z0-9_]*$")
]


def normalize_source_path(value: str) -> str:
    """Use relative paths as configuration keys without accepting parent traversal."""
    path = PurePosixPath(value.replace("\\", "/").strip())
    windows_path = PureWindowsPath(value)
    if not path.parts or path.is_absolute() or windows_path.drive or ".." in path.parts:
        raise ValueError("source_path must be a nonempty relative path without '..'")
    return path.as_posix()


SourcePath = Annotated[str, AfterValidator(normalize_source_path)]


class PythonOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, hide_input_in_errors=True)


class SourceRule(PythonOptions):
    source_path: SourcePath
    document_type: DocumentType = "general"
    ingestion_mode: IngestionMode | None = None


class IngestionOptions(PythonOptions):
    default_mode: IngestionMode = IngestionMode.RAG_ONLY
    category_modes: dict[DocumentType, IngestionMode] = Field(default_factory=dict)
    source_rules: tuple[SourceRule, ...] = ()
    chunk_target_tokens: PositiveInt = 450
    extraction_context_chunks: int = Field(default=0, ge=0, le=2)

    @model_validator(mode="after")
    def unique_sources(self) -> Self:
        # The initial environment is Windows; differently cased rules are ambiguous.
        identities = [rule.source_path.casefold() for rule in self.source_rules]
        if len(identities) != len(set(identities)):
            raise ValueError("source_rules must not assign a source more than once")
        return self

    def policy_for(self, source_path: str) -> tuple[str, IngestionMode]:
        """Resolve explicit source mode, then category mode, then the default."""
        identity = normalize_source_path(source_path).casefold()
        for rule in self.source_rules:
            if rule.source_path.casefold() == identity:
                mode = rule.ingestion_mode
                if mode is None:
                    mode = self.category_modes.get(rule.document_type, self.default_mode)
                return rule.document_type, mode
        return "general", self.category_modes.get("general", self.default_mode)


class QueryFilters(PythonOptions):
    document_types: tuple[DocumentType, ...] = ()
    file_types: tuple[FileType, ...] = ()
    document_ids: tuple[str, ...] = ()
    ingestion_modes: tuple[IngestionMode, ...] = ()


class RetrievalOptions(PythonOptions):
    mode: RetrievalMode = RetrievalMode.COMBINED
    filters: QueryFilters = Field(default_factory=QueryFilters)
    keyword_candidates: PositiveInt = 20
    vector_candidates: PositiveInt = 20
    fused_candidates: PositiveInt = 20
    graph_seed_limit: PositiveInt = 5
    graph_hops: int = Field(default=1, ge=1, le=2)
    graph_relations_per_seed: PositiveInt = 10
    graph_relation_limit: PositiveInt = 30
    evidence_chunk_limit: PositiveInt = 10
    evidence_chunks_per_source: PositiveInt = 4
    evidence_token_budget: PositiveInt = 6000
    allow_keyword_fallback: bool = False
    scope_equipment: bool = True
    equipment_scope: tuple[str, ...] = ()


class ConfigurationError(ValueError):
    """A workflow lacks required settings; messages contain field names only."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="forbid",
        hide_input_in_errors=True,
        validate_assignment=True,
    )

    project_root: Path = PROJECT_ROOT
    documents_dir: Path = Path("data/documents")
    processed_dir: Path = Path("data/processed")
    state_dir: Path = Path("data/state")

    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: HttpUrl = HttpUrl("https://api.deepseek.com")
    deepseek_model: str | None = None
    deepseek_timeout_seconds: PositiveFloat = 60
    deepseek_max_retries: int = Field(default=3, ge=0, le=10)
    deepseek_concurrency: PositiveInt = 1
    deepseek_max_output_tokens: PositiveInt = 2048

    dashscope_api_key: SecretStr | None = None
    embedding_base_url: HttpUrl = HttpUrl("https://dashscope.aliyuncs.com/api/v1")
    embedding_model: str = "text-embedding-v4"
    embedding_dimensions: PositiveInt = 1024
    embedding_timeout_seconds: PositiveFloat = 60
    embedding_max_retries: int = Field(default=3, ge=0, le=10)
    embedding_concurrency: PositiveInt = 1
    embedding_batch_size: int = Field(default=1, ge=1, le=10)
    embedding_max_request_bytes: int = Field(default=8192, ge=1, le=8192)

    elasticsearch_url: HttpUrl = HttpUrl("http://localhost:9200")
    elasticsearch_api_key: SecretStr | None = None
    elasticsearch_username: str | None = None
    elasticsearch_password: SecretStr | None = None
    elasticsearch_timeout_seconds: PositiveFloat = 30
    elasticsearch_ca_certs: Path | None = None

    ingestion: IngestionOptions = Field(default_factory=IngestionOptions)
    retrieval: RetrievalOptions = Field(default_factory=RetrievalOptions)

    @field_validator(
        "deepseek_api_key",
        "deepseek_model",
        "dashscope_api_key",
        "elasticsearch_api_key",
        "elasticsearch_username",
        "elasticsearch_password",
        mode="before",
    )
    @classmethod
    def empty_optional_values(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("embedding_model")
    @classmethod
    def nonempty_model(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("EMBEDDING_MODEL must not be blank")
        return value.strip()

    @model_validator(mode="after")
    def elasticsearch_authentication(self) -> Self:
        has_username = self.elasticsearch_username is not None
        has_password = self.elasticsearch_password is not None
        if has_username != has_password:
            raise ValueError(
                "ELASTICSEARCH_USERNAME and ELASTICSEARCH_PASSWORD must be supplied together"
            )
        if self.elasticsearch_api_key is not None and has_username:
            raise ValueError(
                "Use ELASTICSEARCH_API_KEY or username/password authentication, not both"
            )
        return self

    def resolve_path(self, value: Path) -> Path:
        """Resolve local artifacts independently of the IDE's current directory."""
        return value.resolve() if value.is_absolute() else (self.project_root / value).resolve()

    def _require(self, names: Iterable[str]) -> None:
        missing = [name.upper() for name in names if getattr(self, name) is None]
        if missing:
            raise ConfigurationError("Missing required settings: " + ", ".join(missing))

    def validate_for_ingestion(self, modes: Iterable[IngestionMode | str]) -> None:
        resolved_modes = {IngestionMode(mode) for mode in modes}
        if not resolved_modes:
            raise ConfigurationError("Ingestion requires at least one resolved source mode")
        required = ["dashscope_api_key"]
        if IngestionMode.GRAPH_RAG in resolved_modes:
            required.extend(("deepseek_api_key", "deepseek_model"))
        self._require(required)

    def validate_for_question(self) -> None:
        self._require(("dashscope_api_key", "deepseek_api_key", "deepseek_model"))
