"""Explicit chunk field mappings and authenticated asynchronous client setup."""

from elasticsearch import AsyncElasticsearch
from llama_index.vector_stores.elasticsearch import ElasticsearchStore

from graph_rag.config import Settings

TEXT_FIELD = "content"
VECTOR_FIELD = "embedding"
METADATA_KEYWORD_SUFFIX = ""


def chunk_index_definition(dimensions: int) -> dict:
    if dimensions <= 0:
        raise ValueError("Vector dimensions must be positive")
    return {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0},
        "mappings": {
            "properties": {
                TEXT_FIELD: {
                    "type": "text",
                    "analyzer": "standard",
                    "fields": {"cjk": {"type": "text", "analyzer": "cjk"}},
                },
                VECTOR_FIELD: {
                    "type": "dense_vector",
                    "dims": dimensions,
                    "index": True,
                    "similarity": "cosine",
                },
                "metadata": {
                    "properties": {
                        key: {"type": "keyword"}
                        for key in (
                            "document_id",
                            "doc_id",
                            "ref_doc_id",
                            "generation_id",
                            "file_type",
                            "document_type",
                            "ingestion_mode",
                        )
                    }
                },
            }
        },
    }


def create_elasticsearch_client(settings: Settings) -> AsyncElasticsearch:
    kwargs = {
        "request_timeout": settings.elasticsearch_timeout_seconds,
        "max_retries": 0,
        "verify_certs": True,
    }
    if settings.elasticsearch_api_key:
        kwargs["api_key"] = settings.elasticsearch_api_key.get_secret_value()
    elif settings.elasticsearch_username:
        kwargs["basic_auth"] = (
            settings.elasticsearch_username,
            settings.elasticsearch_password.get_secret_value(),
        )
    if settings.elasticsearch_ca_certs:
        kwargs["ca_certs"] = str(settings.resolve_path(settings.elasticsearch_ca_certs))
    return AsyncElasticsearch(str(settings.elasticsearch_url), **kwargs)


def create_chunk_store(index_name: str, client: AsyncElasticsearch) -> ElasticsearchStore:
    return ElasticsearchStore(
        index_name=index_name,
        es_client=client,
        text_field=TEXT_FIELD,
        vector_field=VECTOR_FIELD,
        distance_strategy="COSINE",
    )
