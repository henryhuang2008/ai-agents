"""Configuration vocabulary shared by ingestion and question answering."""

from enum import StrEnum


class FileType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"


class IngestionMode(StrEnum):
    RAG_ONLY = "rag_only"
    GRAPH_RAG = "graph_rag"


class RetrievalMode(StrEnum):
    RAG = "rag"
    GRAPH_RAG = "graph_rag"
    COMBINED = "combined"
