"""Run-local provenance registry and exact excerpt checks."""

from dataclasses import dataclass, field
from typing import Literal, cast

from plan_and_execute.models import EvidenceRecord, SourceRecord, TaskResult
from plan_and_execute.tools.fetch import Document, SourceError, content_hash


@dataclass
class EvidenceStore:
    sources: dict[str, SourceRecord] = field(default_factory=dict)
    evidence: dict[str, EvidenceRecord] = field(default_factory=dict)
    fetched: dict[str, str] = field(default_factory=dict)
    allowed_urls: set[str] = field(default_factory=set)

    def register(self, requested_url: str, document: Document, mode: str) -> SourceRecord:
        digest = content_hash(document.text)
        source_id = "source-" + content_hash(document.url + digest)[:12]
        source = SourceRecord(
            source_id=source_id,
            requested_url=requested_url,
            url=document.url,
            title=document.title,
            publisher=document.publisher,
            published_at=document.published_at,
            retrieved_at=document.retrieved_at,
            content_hash=digest,
            text=document.text,
            source_mode=cast(Literal["fixture", "web"], mode),
        )
        self.sources[source_id] = source
        self.fetched[requested_url] = source_id
        self.fetched[document.url] = source_id
        self.allowed_urls.add(document.url)
        return source

    def extract(self, task_id: str, source_id: str, excerpt: str | None = None) -> EvidenceRecord:
        source = self.sources.get(source_id)
        if source is None:
            raise SourceError("Evidence requires an existing fetched source")
        if excerpt is None:
            excerpt = source.text
        for existing in self.evidence.values():
            if (
                existing.task_id == task_id
                and existing.source_id == source_id
                and existing.excerpt == excerpt
            ):
                return existing
        start = source.text.find(excerpt)
        if not excerpt.strip() or start < 0:
            raise SourceError("Excerpt must match the fetched text exactly")
        evidence = EvidenceRecord(
            evidence_id=f"evidence-{len(self.evidence) + 1}",
            task_id=task_id,
            source_id=source_id,
            excerpt=excerpt,
            start=start,
            end=start + len(excerpt),
        )
        self.evidence[evidence.evidence_id] = evidence
        return evidence

    def validate_ids(self, ids: list[str], *, superseded: set[str] | None = None):
        for evidence_id in ids:
            evidence = self.evidence.get(evidence_id)
            if evidence is None:
                raise ValueError("Unknown evidence reference")
            source = self.sources.get(evidence.source_id)
            if source is None or source.text[evidence.start : evidence.end] != evidence.excerpt:
                raise ValueError("Invalid evidence provenance or location")
            if superseded and evidence.task_id in superseded:
                raise ValueError("Superseded evidence cannot support accepted work")

    def validate_result(self, result: TaskResult, task_id: str, superseded: set[str]):
        if result.task_id != task_id:
            raise ValueError("Result belongs to a different task")
        if result.status == "completed" and not result.findings:
            raise ValueError("Completed research tasks need supported findings")
        self.validate_ids(
            [eid for finding in result.findings for eid in finding.evidence_ids],
            superseded=superseded,
        )
