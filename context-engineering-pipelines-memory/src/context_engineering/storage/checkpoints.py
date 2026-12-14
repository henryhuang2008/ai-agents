"""Configure the official PostgreSQL saver, without a second snapshot mechanism."""

from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
import psycopg
from psycopg.rows import dict_row

ALLOWED_RECORDS = [
    ("context_engineering.contracts", name) for name in
    ["TaskIdentity", "Scope", "SourceReference", "PromptReference", "ArtifactReference"]
] + [
    ("context_engineering.history.models", "HistoryEvent"),
    ("context_engineering.llm.contracts", "ModelConfiguration"),
    ("context_engineering.graph.state", "ConversationSummary"),
] + [
    ("context_engineering.memory.models", name) for name in
    ["EpisodicMemory", "SemanticMemory", "ProceduralMemory", "MemoryExtraction", "IncidentReport", "EvidenceFinding"]
]


@contextmanager
def open_checkpointer(settings):
    with psycopg.connect(
        settings.database_url.get_secret_value(), autocommit=True, prepare_threshold=0,
        row_factory=dict_row, connect_timeout=5,
    ) as connection:
        saver = PostgresSaver(connection, serde=JsonPlusSerializer(allowed_msgpack_modules=ALLOWED_RECORDS))
        saver.setup()
        yield saver
