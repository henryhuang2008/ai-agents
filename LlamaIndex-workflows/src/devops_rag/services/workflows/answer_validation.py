from devops_rag.models.queries import (
    Citation,
    DraftAnswer,
    GroundedStatement,
    QueryResponse,
)
from devops_rag.models.retrieval import RetrievedChunk


def _citation(index: int, chunk: RetrievedChunk) -> Citation:
    meta = chunk.metadata
    return Citation(
        id=index,
        chunk_id=meta.chunk_id,
        document_id=meta.document_id,
        title=meta.title,
        source_url=meta.source_url,
        excerpt=chunk.text,
        score=chunk.score,
        rerank_score=chunk.rerank_score,
    )


def _cited_ids(draft: DraftAnswer) -> list[str]:
    return list(
        dict.fromkeys(
            chunk_id
            for statement in draft.statements
            for chunk_id in statement.citation_ids
        )
    )


def _paragraph(statement: GroundedStatement, numbers: dict[str, int]) -> str:
    citations = " ".join(
        f"[{numbers[chunk_id]}]" for chunk_id in dict.fromkeys(statement.citation_ids)
    )
    return f"{statement.text} {citations}"


def validate_answer(
    draft: DraftAnswer,
    chunks: list[RetrievedChunk],
    *,
    retrieval_attempts: int = 1,
) -> QueryResponse | None:
    if not draft.statements:
        return None
    evidence = {chunk.metadata.chunk_id: chunk for chunk in chunks}
    ids = _cited_ids(draft)
    if not ids or any(chunk_id not in evidence for chunk_id in ids):
        return None
    if any(not statement.citation_ids for statement in draft.statements):
        return None
    numbers = {chunk_id: index for index, chunk_id in enumerate(ids, start=1)}
    citations = [_citation(numbers[chunk_id], evidence[chunk_id]) for chunk_id in ids]
    paragraphs = [_paragraph(statement, numbers) for statement in draft.statements]
    return QueryResponse(
        status="answered",
        answer="\n\n".join(paragraphs),
        citations=citations,
        retrieval_attempts=retrieval_attempts,
    )
