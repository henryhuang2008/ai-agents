import re
from typing import cast

from sqlalchemy import and_, func, literal, literal_column, or_, select
from sqlalchemy.sql.elements import ColumnElement

from app.agent.tools.common import Evidence, ToolContext, ToolInputError, ToolResult
from app.data.contracts import RunbookQuery
from db.models import Runbook, RunbookChunk, RunbookService, RunbookTag


class RunbookEvidence(Evidence):
    title: str
    source_path: str
    section_heading: str
    content: str
    content_hash: str
    relevance: float


def search_runbooks(context: ToolContext, query: RunbookQuery) -> ToolResult[RunbookEvidence]:
    service_id = context.service_id(query.service)
    vector = func.to_tsvector(literal_column("'english'::regconfig"), RunbookChunk.search_text)
    terms = func.plainto_tsquery(literal_column("'english'::regconfig"), query.query)
    postgres = context.db.get_bind().dialect.name == "postgresql"
    if not re.search(r"[a-zA-Z0-9]", query.query):
        raise ToolInputError("Runbook search needs at least one keyword")
    match: ColumnElement[bool]
    rank: ColumnElement[float]
    if postgres:
        match = vector.op("@@")(terms)
        rank = func.ts_rank_cd(vector, terms)
    else:
        # SQLite fixture fallback is lexical, not a replacement for PostgreSQL ranking/stemming.
        words = re.findall(r"[a-zA-Z0-9_]+", query.query)
        match = and_(*(RunbookChunk.search_text.icontains(word, autoescape=True) for word in words))
        rank = literal(1.0)
    statement = (
        select(RunbookChunk, Runbook, rank.label("score"))
        .join(Runbook, Runbook.id == RunbookChunk.runbook_id)
        .where(
            Runbook.collection == context.runbook_collection,
            match,
            or_(
                ~select(RunbookService.runbook_id)
                .where(RunbookService.runbook_id == Runbook.id)
                .exists(),
                select(RunbookService.runbook_id)
                .where(
                    RunbookService.runbook_id == Runbook.id,
                    RunbookService.service_id == service_id,
                )
                .exists(),
            ),
        )
    )
    for tag in set(query.tags):
        statement = statement.where(
            select(RunbookTag.runbook_id)
            .where(
                RunbookTag.runbook_id == Runbook.id,
                RunbookTag.tag == tag,
            )
            .exists()
        )
    rows = list(
        context.db.execute(
            statement.order_by(
                rank.desc(),
                Runbook.source_key,
                RunbookChunk.ordinal,
            ).limit(query.limit + 1)
        )
    )
    items: list[RunbookEvidence] = []
    for row in rows[: query.limit]:
        # SQLAlchemy 2.1's runtime Row iterates as object; the selected column order is fixed.
        chunk = cast(RunbookChunk, row[0])
        book = cast(Runbook, row[1])
        score = cast(float, row[2])
        items.append(
            RunbookEvidence(
                evidence_ref=f"runbook:{book.id}/chunk:{chunk.id}@{book.content_hash}",
                source_type="runbook",
                title=book.title,
                source_path=book.source_path,
                section_heading=chunk.section_heading,
                content=chunk.content,
                content_hash=book.content_hash,
                relevance=float(score),
            )
        )
    return ToolResult(items=items, truncated=len(rows) > query.limit)
