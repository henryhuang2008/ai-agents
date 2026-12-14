"""Order-scoped policy retrieval using a small local keyword search."""

import re
import unicodedata
from collections import Counter

from react_support.config import Settings
from react_support.rag.documents import load_policy_corpus, split_policy_corpus
from react_support.rag.evidence import find_conflicts, select_evidence
from react_support.rag.schemas import (
    ChunkingConfig,
    PolicyChunk,
    PolicyCitation,
    PolicyEvidence,
    PolicyMetadata,
    PolicyRetrievalContext,
)
from react_support.services.clock import BusinessClock, SystemClock
from react_support.services.orders import OrderSelection

_STOPWORDS = {
    "a", "an", "and", "are", "can", "do", "for", "get", "i", "in", "is", "it",
    "me", "my", "of", "on", "or", "please", "the", "to", "we", "what", "when",
    "where", "with", "you", "your",
}


class PolicyRetriever:
    def __init__(self, settings: Settings, *, clock: BusinessClock | None = None) -> None:
        self._settings = settings
        self._clock = clock or BusinessClock(SystemClock(), settings.timezone)

    def validate_sources(self) -> None:
        """Check policy files before the application initializes simulated state."""
        self._chunks()

    def retrieve(self, selection: OrderSelection, question: str) -> PolicyEvidence:
        context = self._context(selection)
        corpus = load_policy_corpus(self._settings.policy_source_dir)
        chunks = split_policy_corpus(
            corpus,
            ChunkingConfig(
                chunk_size=self._settings.policy_chunk_size,
                chunk_overlap=self._settings.policy_chunk_overlap,
            ),
        )
        metadata: dict[str, PolicyMetadata] = {}
        missing_date = False
        for document in corpus.documents:
            policy = document.metadata
            if not _matches_scope(policy, context):
                continue
            basis = {
                "purchase_date": context.purchased_on,
                "delivery_date": context.delivered_on,
                "request_date": context.requested_on,
            }[policy.date_basis]
            if basis is None:
                missing_date = True
            elif policy.effective_from <= basis and (
                policy.effective_to is None or basis <= policy.effective_to
            ):
                metadata[policy.document_key] = policy

        notes: list[str] = []
        if context.delivered_on is None:
            notes.append(
                "The order has no recorded delivery date; delivery-based windows are unknown."
            )
        if missing_date:
            notes.append(
                "Some scoped policies cannot be selected because their date basis is missing."
            )
        if not metadata:
            return PolicyEvidence(
                status="insufficient_evidence" if missing_date else "no_applicable_policy",
                context=context,
                notes=tuple(notes)
                or ("No policy version matches the order's scope and dates.",),
            )

        eligible = tuple(chunk for chunk in chunks if chunk.metadata.document_key in metadata)
        query = f"{context.product_name} {context.category} {question}"
        ranked = _rank_chunks(query, eligible)[: self._settings.policy_candidate_count]
        conflicts = find_conflicts(metadata)
        common = {
            "context": context,
            "applicable_documents": tuple(sorted(metadata)),
            "overrides": {
                key: tuple(target for target in value.overrides if target in metadata)
                for key, value in metadata.items()
                if value.overrides
            },
            "conflicts": conflicts,
        }
        if not ranked and not conflicts:
            return PolicyEvidence(
                **common,
                status="insufficient_evidence",
                notes=tuple(notes)
                + ("No policy passage matched the product and question keywords.",),
            )

        evidence = select_evidence(
            eligible,
            ranked,
            metadata,
            conflicts,
            max_excerpts=self._settings.policy_max_excerpts,
            max_characters=self._settings.policy_max_evidence_chars,
        )
        if evidence.unresolved_sections:
            notes.append("Required evidence exceeds the budget; do not assume omitted qualifications.")
        if conflicts:
            notes.append("Policies declare a conflict or have unresolved overlapping versions.")
        status = (
            "conflicting_evidence"
            if conflicts
            else "insufficient_evidence"
            if evidence.unresolved_sections or missing_date
            else "found"
        )
        return PolicyEvidence(
            **common,
            status=status,
            citations=tuple(_citation(chunk) for chunk in evidence.chunks),
            unresolved_sections=evidence.unresolved_sections,
            notes=tuple(notes),
        )

    def validate_evidence(self, selection: OrderSelection, evidence: PolicyEvidence) -> bool:
        """Revalidate saved citations against current source text, scope and dates."""
        context = self._context(selection)
        if (
            evidence.context != context
            or evidence.status != "found"
            or evidence.conflicts
            or evidence.unresolved_sections
            or not evidence.citations
        ):
            return False
        try:
            corpus = load_policy_corpus(self._settings.policy_source_dir)
            chunks = split_policy_corpus(
                corpus,
                ChunkingConfig(
                    chunk_size=self._settings.policy_chunk_size,
                    chunk_overlap=self._settings.policy_chunk_overlap,
                ),
            )
        except ValueError:
            return False
        metadata = _applicable_metadata(corpus.documents, context)
        if tuple(sorted(metadata)) != evidence.applicable_documents or find_conflicts(metadata):
            return False
        eligible = tuple(chunk for chunk in chunks if chunk.metadata.document_key in metadata)
        by_id = {chunk.chunk_id: chunk for chunk in eligible}
        if len({citation.citation_id for citation in evidence.citations}) != len(
            evidence.citations
        ):
            return False
        saved = []
        for citation in evidence.citations:
            chunk = by_id.get(citation.citation_id)
            if chunk is None or _citation(chunk) != citation:
                return False
            saved.append(chunk)
        complete = select_evidence(
            eligible,
            tuple(saved),
            metadata,
            (),
            max_excerpts=self._settings.policy_max_excerpts,
            max_characters=self._settings.policy_max_evidence_chars,
        )
        return (
            not complete.unresolved_sections
            and {chunk.chunk_id for chunk in complete.chunks} == {chunk.chunk_id for chunk in saved}
        )

    def _chunks(self) -> tuple[PolicyChunk, ...]:
        corpus = load_policy_corpus(self._settings.policy_source_dir)
        return split_policy_corpus(
            corpus,
            ChunkingConfig(
                chunk_size=self._settings.policy_chunk_size,
                chunk_overlap=self._settings.policy_chunk_overlap,
            ),
        )

    def _context(self, selection: OrderSelection) -> PolicyRetrievalContext:
        order, item = selection.order, selection.item
        timezone = self._clock.timezone
        return PolicyRetrievalContext(
            order_id=order.order_id,
            item_id=item.item_id,
            product_id=item.product_id,
            product_name=item.product_name,
            category=item.category,
            region=order.region.upper(),
            purchased_on=order.purchased_at.astimezone(timezone).date(),
            delivered_on=order.delivered_at.astimezone(timezone).date()
            if order.delivered_at
            else None,
            requested_on=self._clock.today(),
            business_timezone=timezone.key,
        )


def _applicable_metadata(documents, context: PolicyRetrievalContext) -> dict[str, PolicyMetadata]:
    metadata: dict[str, PolicyMetadata] = {}
    for document in documents:
        policy = document.metadata
        if not _matches_scope(policy, context):
            continue
        basis = {
            "purchase_date": context.purchased_on,
            "delivery_date": context.delivered_on,
            "request_date": context.requested_on,
        }[policy.date_basis]
        if basis is not None and policy.effective_from <= basis and (
            policy.effective_to is None or basis <= policy.effective_to
        ):
            metadata[policy.document_key] = policy
    return metadata


def _matches_scope(policy: PolicyMetadata, context: PolicyRetrievalContext) -> bool:
    regions = {region.upper() for region in policy.regions}
    categories = {category.casefold() for category in policy.product_categories}
    return ("*" in regions or context.region in regions) and (
        "*" in categories or context.category.casefold() in categories
    )


def _tokens(text: str) -> Counter[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens = re.findall(r"[\u3400-\u9fff]|[^\W_]+", normalized)
    return Counter(
        token
        for token in tokens
        if (token not in _STOPWORDS and len(token) > 1)
        or "\u3400" <= token <= "\u9fff"
    )


def _rank_chunks(query: str, chunks: tuple[PolicyChunk, ...]) -> tuple[PolicyChunk, ...]:
    terms = _tokens(query)
    if not terms:
        return ()
    scored: list[tuple[float, str, PolicyChunk]] = []
    for chunk in chunks:
        passage = _tokens(f"{chunk.heading} {chunk.text}")
        overlap = 0
        for term, count in terms.items():
            matches = sum(
                passage[candidate]
                for candidate in passage
                if candidate == term
                or (min(len(term), len(candidate)) >= 4 and candidate.startswith(term))
                or (min(len(term), len(candidate)) >= 4 and term.startswith(candidate))
            )
            overlap += min(count, matches)
        if overlap:
            score = overlap / sum(terms.values())
            scored.append((-score, chunk.chunk_id, chunk))
    scored.sort(key=lambda row: (row[0], row[1]))
    return tuple(chunk for _, _, chunk in scored)


def _citation(chunk: PolicyChunk) -> PolicyCitation:
    return PolicyCitation(
        citation_id=chunk.chunk_id,
        policy_id=chunk.metadata.policy_id,
        version=chunk.metadata.version,
        title=chunk.metadata.title,
        section=chunk.heading,
        source_path=chunk.source_path,
        text=chunk.text,
        effective_from=chunk.metadata.effective_from,
        effective_to=chunk.metadata.effective_to,
    )
