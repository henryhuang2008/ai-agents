"""Run synthetic provider and Elasticsearch connection checks."""

import asyncio
import json
import math
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode
from llama_index.core.vector_stores.types import (
    MetadataFilter,
    MetadataFilters,
    VectorStoreQuery,
)
from pydantic import BaseModel, ConfigDict

from graph_rag.config import ConfigurationError, Settings
from graph_rag.llm.deepseek import DeepSeekClient
from graph_rag.llm.embeddings import BailianEmbedding, estimated_embedding_tokens
from graph_rag.llm.transport import ProviderError
from graph_rag.storage.elasticsearch import (
    METADATA_KEYWORD_SUFFIX,
    TEXT_FIELD,
    chunk_index_definition,
    create_chunk_store,
    create_elasticsearch_client,
)

RUN_ELASTICSEARCH = True
RUN_BAILIAN = True
RUN_DEEPSEEK = True
# Application workflows still require DEEPSEEK_MODEL to be configured separately.
DEEPSEEK_PROBE_MODEL = "deepseek-flash"


class ProbeReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ok"]


@dataclass
class CheckResult:
    name: str
    status: Literal["passed", "pending", "failed"]
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def check_bailian(settings: Settings) -> CheckResult:
    if settings.dashscope_api_key is None:
        return CheckResult("bailian", "pending", {"missing": ["DASHSCOPE_API_KEY"]})
    texts = ["Pump P-101 inspection record.", "泵 P-101 的检查记录。"]
    query_text = "Which inspection applies to P-101?"
    with BailianEmbedding(settings) as embeddings:
        documents = embeddings.get_text_embedding_batch(texts, show_progress=False)
        query = embeddings.get_query_embedding(query_text)
        estimated = sum(estimated_embedding_tokens(text) for text in [*texts, query_text])
        if embeddings.usage.get("total_tokens", 0) > estimated:
            raise ProviderError("Conservative embedding estimate failed on the sample inputs")
        return CheckResult(
            "bailian",
            "passed",
            {
                "model": settings.embedding_model,
                "dimensions": len(query),
                "document_vectors": len(documents),
                "roles": ["document", "query"],
                "transport": "native DashScope",
                "vector_norms": [
                    round(math.sqrt(sum(x * x for x in vector)), 6)
                    for vector in [*documents, query]
                ],
                "normalization": "provider vectors preserved; cosine downstream",
                "usage": embeddings.usage,
                "sample_estimated_token_upper_bound": estimated,
            },
        )


def check_deepseek(settings: Settings) -> CheckResult:
    missing = [
        name.upper()
        for name in ("deepseek_api_key", "deepseek_model")
        if getattr(settings, name) is None
    ]
    if missing:
        return CheckResult("deepseek", "pending", {"missing": missing})
    with DeepSeekClient(settings) as client:
        models = client.available_models()
        if settings.deepseek_model not in models:
            return CheckResult("deepseek", "failed", {"reason": "Configured model not in catalog"})
        text = client.complete("Reply with the single word OK.")
        reply = client.complete_json("Return a JSON object with status equal to ok.", ProbeReply)
        if text.strip().upper().rstrip(".") != "OK":
            return CheckResult("deepseek", "failed", {"reason": "Unexpected synthetic reply"})
        return CheckResult(
            "deepseek",
            "passed",
            {
                "model": settings.deepseek_model,
                "chat": True,
                "json_schema": reply.status == "ok",
                "thinking": "disabled",
                "usage": client.usage,
            },
        )


async def check_elasticsearch(settings: Settings) -> CheckResult:
    client = create_elasticsearch_client(settings)
    index = "rag-compat-" + uuid4().hex
    alias = index + "-read"
    created = False
    try:
        info = await client.info()
        version = info["version"]["number"]
        if version.split(".")[0] != "8":
            return CheckResult("elasticsearch", "failed", {"reason": "Expected server major 8"})
        await client.indices.create(index=index, **chunk_index_definition(3))
        created = True
        store = create_chunk_store(index, client)
        metadata = {
            "generation_id": "compatibility",
            "file_type": "pdf",
            "document_type": "manual",
            "ingestion_mode": "rag_only",
            "pages": [2, 3],
        }
        nodes = [
            TextNode(
                id_="compat-english",
                text="Pump P-101 high vibration inspection.",
                embedding=[1.0, 0.0, 0.0],
                metadata=metadata,
                relationships={NodeRelationship.SOURCE: RelatedNodeInfo(node_id="compat-document")},
            ),
            TextNode(
                id_="compat-chinese",
                text="泵的振动检查。",
                embedding=[0.0, 1.0, 0.0],
                metadata=metadata,
            ),
        ]
        ids = await store.async_add(nodes, create_index_if_not_exists=False)
        await client.indices.refresh(index=index)
        restored = await store.aget_nodes(node_ids=["compat-english"])
        if ids != [node.node_id for node in nodes] or restored[0].metadata["pages"] != [2, 3]:
            raise ProviderError("ElasticsearchStore ID/metadata round-trip failed")
        dense = await store.aquery(
            VectorStoreQuery(
                query_embedding=[1.0, 0.0, 0.0],
                similarity_top_k=1,
                filters=MetadataFilters(
                    filters=[MetadataFilter(key="ingestion_mode", value="rag_only")]
                ),
            ),
            metadata_keyword_suffix=METADATA_KEYWORD_SUFFIX,
        )
        if dense.ids != ["compat-english"]:
            raise ProviderError("Elasticsearch vector/filter contract failed")
        lexical = await client.search(
            index=index,
            query={
                "multi_match": {"query": "振动检查", "fields": [TEXT_FIELD, TEXT_FIELD + ".cjk"]}
            },
        )
        if not lexical["hits"]["hits"]:
            raise ProviderError("Elasticsearch multilingual lexical check failed")
        await client.indices.update_aliases(actions=[{"add": {"index": index, "alias": alias}}])
        aliases = await client.indices.get_alias(name=alias)
        if index not in aliases:
            raise ProviderError("Elasticsearch alias check failed")
        raw = await client.get(index=index, id="compat-english")
        source_metadata = raw["_source"]["metadata"]
        if source_metadata["document_id"] != "compat-document":
            raise ProviderError("LlamaIndex source reference was not preserved")
        return CheckResult(
            "elasticsearch",
            "passed",
            {
                "server": version,
                "ids": "preserved",
                "metadata": "pages and source reference preserved",
                "vector_dimensions": 3,
                "vectors": "synthetic; independent of paid embedding calls",
                "filters": "explicit keyword fields; empty metadata keyword suffix",
                "analyzers": ["standard", "cjk"],
                "permissions": [
                    "create_index",
                    "index",
                    "search",
                    "manage_aliases",
                    "delete_index",
                ],
                "disposable_index": index,
                "cleanup": "deleted on exit",
            },
        )
    finally:
        try:
            if created:
                await client.indices.delete(index=index)
        finally:
            await client.close()


def run_compatibility_checks(
    settings: Settings, *, elasticsearch: bool = True, bailian: bool = True, deepseek: bool = True
) -> list[CheckResult]:
    results = []
    for name, enabled, operation in (
        ("elasticsearch", elasticsearch, lambda: asyncio.run(check_elasticsearch(settings))),
        ("bailian", bailian, lambda: check_bailian(settings)),
        ("deepseek", deepseek, lambda: check_deepseek(settings)),
    ):
        if not enabled:
            results.append(CheckResult(name, "pending", {"reason": "Disabled in Python settings"}))
            continue
        try:
            results.append(operation())
        except (ProviderError, ConfigurationError) as exc:
            results.append(CheckResult(name, "failed", {"reason": str(exc)}))
        except Exception as exc:
            # Provider exception strings can contain request bodies; retain type only.
            results.append(CheckResult(name, "failed", {"error_type": type(exc).__name__}))
    return results


def main() -> None:
    settings = Settings()
    probe_settings = settings.model_copy(
        update={
            "deepseek_model": settings.deepseek_model or DEEPSEEK_PROBE_MODEL,
            "deepseek_timeout_seconds": 20,
            "deepseek_max_retries": 0,
            "deepseek_max_output_tokens": 64,
            "embedding_timeout_seconds": 20,
            "embedding_max_retries": 0,
            "embedding_batch_size": 2,
            "elasticsearch_timeout_seconds": 10,
        }
    )
    results = run_compatibility_checks(
        probe_settings,
        elasticsearch=RUN_ELASTICSEARCH,
        bailian=RUN_BAILIAN,
        deepseek=RUN_DEEPSEEK,
    )
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "checks": [result.to_dict() for result in results],
    }
    output = settings.resolve_path(settings.state_dir) / "stage-2-compatibility.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Local report: {output}")
    if any(result.status == "failed" for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
