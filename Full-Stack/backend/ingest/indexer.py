import hashlib
import tomllib
import uuid
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.data.contracts import Contract, Slug, SourceKey
from db.models import Runbook, RunbookChunk, RunbookService, RunbookTag, Service, utcnow
from ingest.chunking import Section, chunk_markdown


class RunbookMetadata(Contract):
    id: SourceKey
    title: str = Field(min_length=1, max_length=200)
    services: list[Slug] = Field(default_factory=list, max_length=20)
    tags: list[Slug] = Field(default_factory=list, max_length=20)


class IngestReport(Contract):
    collection: str
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    errors: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ParsedRunbook:
    metadata: RunbookMetadata
    source_path: str
    content_hash: str
    content: str
    sections: list[Section]


def parse_runbook(path: Path, root: Path) -> ParsedRunbook:
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError("Runbook must be a regular file inside the selected source directory")
    if path.stat().st_size > 128_000:
        raise ValueError("Runbook exceeds 128 KB")
    raw = path.read_bytes()
    if len(raw) > 128_000:
        raise ValueError("Runbook exceeds 128 KB")
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    lines = text.splitlines()
    if not lines or lines[0] != "+++":
        raise ValueError("Runbook must start with +++ TOML metadata")
    try:
        closing = lines.index("+++", 1)
    except ValueError:
        raise ValueError("Missing closing +++ metadata delimiter") from None
    metadata = RunbookMetadata.model_validate(tomllib.loads("\n".join(lines[1:closing])))
    content = "\n".join(lines[closing + 1 :]).strip()
    relative = path.relative_to(root).as_posix()
    if len(relative) > 500:
        raise ValueError("Runbook relative path exceeds 500 characters")
    return ParsedRunbook(
        metadata,
        relative,
        hashlib.sha256(text.encode()).hexdigest(),
        content,
        chunk_markdown(content),
    )


def _replace_children(db: Session, record: Runbook, parsed: ParsedRunbook) -> None:
    for table in (RunbookChunk, RunbookService, RunbookTag):
        db.execute(delete(table).where(table.runbook_id == record.id))
    for name in sorted(set(parsed.metadata.services)):
        service = db.scalar(select(Service).where(Service.name == name))
        if service is None:
            raise ValueError(
                "Runbook refers to an unknown service; seed the service registry first"
            )
        db.add(RunbookService(runbook_id=record.id, service_id=service.id))
    for tag in sorted(set(parsed.metadata.tags)):
        db.add(RunbookTag(runbook_id=record.id, tag=tag))
    keywords = " ".join(parsed.metadata.tags)
    for ordinal, section in enumerate(parsed.sections):
        db.add(
            RunbookChunk(
                id=uuid.uuid5(record.id, f"chunk/{ordinal}"),
                runbook_id=record.id,
                ordinal=ordinal,
                section_heading=section.heading,
                content=section.content,
                search_text=f"{record.title}\n{keywords}\n{section.heading}\n{section.content}",
            )
        )


def ingest_directory(
    db: Session, source: Path, *, collection: str = "company", prune: bool = False
) -> IngestReport:
    # Validate scope independently from document metadata, before any database writes.
    class Scope(Contract):
        collection: Slug

    Scope(collection=collection)
    report = IngestReport(collection=collection)
    source = source.resolve()
    if not source.is_dir():
        report.errors.append("Source directory does not exist")
        return report
    files = sorted(path for path in source.rglob("*.md") if path.is_file())
    if not files:
        report.errors.append("No Markdown files found; refusing empty-source reconciliation")
        return report
    documents: list[ParsedRunbook] = []
    for path in files:
        try:
            documents.append(parse_runbook(path, source))
        except (OSError, UnicodeError, ValueError) as exc:
            if isinstance(exc, ValidationError):
                details = "; ".join(
                    f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
                )
            else:
                details = str(exc).splitlines()[0][:200]
            report.errors.append(f"{path.relative_to(source).as_posix()}: {details}")
    keys = [doc.metadata.id for doc in documents]
    if len(set(keys)) != len(keys):
        report.errors.append("Duplicate runbook metadata id; no documents were changed")
        return report
    seen: set[uuid.UUID] = set()
    for doc in documents:
        identifier = uuid.uuid5(
            uuid.NAMESPACE_URL, f"incident-assistant/runbook/{collection}/{doc.metadata.id}"
        )
        seen.add(identifier)
        try:
            with db.begin_nested():
                record = db.scalar(
                    select(Runbook).where(Runbook.id == identifier).with_for_update()
                )
                collision = db.scalar(
                    select(Runbook.id).where(
                        Runbook.collection == collection,
                        Runbook.source_path == doc.source_path,
                        Runbook.id != identifier,
                    )
                )
                if collision:
                    raise ValueError(
                        "Source path is indexed under another id; preserve stable metadata ids"
                    )
                if (
                    record
                    and record.content_hash == doc.content_hash
                    and record.source_path == doc.source_path
                ):
                    outcome = "unchanged"
                else:
                    outcome = "updated" if record else "created"
                    if record is None:
                        record = Runbook(
                            id=identifier, collection=collection, source_key=doc.metadata.id
                        )
                        db.add(record)
                    record.title = doc.metadata.title
                    record.source_path = doc.source_path
                    record.content = doc.content
                    record.content_hash = doc.content_hash
                    record.indexed_at = utcnow()
                    db.flush()
                    _replace_children(db, record, doc)
                    db.flush()
            setattr(report, outcome, getattr(report, outcome) + 1)
        except ValueError as exc:
            report.errors.append(f"{doc.source_path}: {exc}")
    # An invalid file must never be interpreted as a deleted document.
    if prune and not report.errors:
        stale = list(
            db.scalars(
                select(Runbook.id).where(
                    Runbook.collection == collection,
                    Runbook.id.not_in(seen),
                )
            )
        )
        for identifier in stale:
            for table in (RunbookChunk, RunbookService, RunbookTag):
                db.execute(delete(table).where(table.runbook_id == identifier))
            db.execute(delete(Runbook).where(Runbook.id == identifier))
        report.removed = len(stale)
    return report
