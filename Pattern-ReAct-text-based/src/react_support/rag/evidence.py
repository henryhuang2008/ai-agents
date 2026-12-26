"""Metadata conflict checks and bounded evidence bundles; no eligibility rules."""

from dataclasses import dataclass
from itertools import combinations

from react_support.rag.schemas import PolicyChunk, PolicyConflict, PolicyMetadata


@dataclass(frozen=True)
class EvidenceSelection:
    chunks: tuple[PolicyChunk, ...]
    unresolved_sections: tuple[str, ...]


def find_conflicts(metadata: dict[str, PolicyMetadata]) -> tuple[PolicyConflict, ...]:
    """Detect explicit conflicts and overlapping versions, not arbitrary prose contradictions."""
    conflicts: list[PolicyConflict] = []
    for left, right in combinations(sorted(metadata), 2):
        first, second = metadata[left], metadata[right]
        if right in first.conflicts_with or left in second.conflicts_with:
            conflicts.append(PolicyConflict(documents=(left, right), reason="declared_conflict"))
        elif first.policy_id == second.policy_id:
            if not _overrides(left, right, metadata) and not _overrides(right, left, metadata):
                conflicts.append(
                    PolicyConflict(documents=(left, right), reason="overlapping_versions")
                )
    return tuple(conflicts)


def select_evidence(
    chunks: tuple[PolicyChunk, ...],
    ranked: tuple[PolicyChunk, ...],
    metadata: dict[str, PolicyMetadata],
    conflicts: tuple[PolicyConflict, ...],
    *,
    max_excerpts: int,
    max_characters: int,
) -> EvidenceSelection:
    sections: dict[str, list[PolicyChunk]] = {}
    for chunk in chunks:
        sections.setdefault(chunk.section_key, []).append(chunk)
    for values in sections.values():
        values.sort(key=lambda chunk: chunk.ordinal)

    def representative(document: str) -> list[str]:
        nearest = next((chunk for chunk in ranked if chunk.metadata.document_key == document), None)
        # When search omitted an applicable conflict document, retain all its
        # sections or explicitly report that they cannot fit the budget.
        return (
            [nearest.section_key]
            if nearest
            else [
                key
                for key, values in sections.items()
                if values[0].metadata.document_key == document
            ]
        )

    required = [ranked[0].section_key] if ranked else []
    overriding = {key for key, value in metadata.items() if value.overrides}
    for key in sorted(overriding, key=lambda item: (-len(metadata[item].overrides), item)):
        # Incoming section references name the author's exception entry clauses.
        entry = sorted(
            {
                target
                for document in metadata.values()
                for references in document.related_sections.values()
                for target in references
                if target.split("#", 1)[0] == key and target in sections
            }
        )
        required.extend(
            entry
            or [
                section
                for section, values in sections.items()
                if values[0].metadata.document_key == key
            ]
        )
    for conflict in conflicts:
        for key in conflict.documents:
            required.extend(representative(key))

    def closure(roots: list[str]) -> list[str]:
        queue = list(roots)
        result: list[str] = []
        seen: set[str] = set()
        while queue:
            key = queue.pop(0)
            if key in seen or key not in sections:
                continue
            seen.add(key)
            result.append(key)
            sample = sections[key][0]
            queue.extend(sample.metadata.related_sections.get(sample.section_id, ()))
        return result

    selected: list[PolicyChunk] = []
    selected_sections: set[str] = set()
    unresolved: list[str] = []

    def fits(values: list[PolicyChunk]) -> bool:
        return (
            len(selected) + len(values) <= max_excerpts
            and sum(len(chunk.text) for chunk in selected + values) <= max_characters
        )

    for key in closure(required):
        group = sections[key]
        if fits(group):
            selected.extend(group)
            selected_sections.add(key)
        else:
            unresolved.append(key)
    # Optional candidates enter only together with their complete supporting closure.
    for candidate in ranked:
        needed = [key for key in closure([candidate.section_key]) if key not in selected_sections]
        group = [chunk for key in needed for chunk in sections[key]]
        if group and fits(group):
            selected.extend(group)
            selected_sections.update(needed)
    return EvidenceSelection(tuple(selected), tuple(unresolved))


def _overrides(source: str, target: str, metadata: dict[str, PolicyMetadata]) -> bool:
    queue = list(metadata[source].overrides)
    seen: set[str] = set()
    while queue:
        key = queue.pop()
        if key == target:
            return True
        if key in metadata and key not in seen:
            seen.add(key)
            queue.extend(metadata[key].overrides)
    return False
