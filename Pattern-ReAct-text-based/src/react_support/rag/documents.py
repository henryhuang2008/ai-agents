"""Read JSON-front-matter Markdown policies and retain citable source text."""

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from react_support.rag.schemas import (
    ChunkingConfig,
    PolicyChunk,
    PolicyDocument,
    PolicyMetadata,
    PolicySection,
)


class PolicyDocumentError(ValueError):
    """The approved local corpus is missing or contains invalid policy metadata."""


@dataclass(frozen=True)
class PolicyCorpus:
    documents: tuple[PolicyDocument, ...]

    @property
    def hashes(self) -> dict[str, str]:
        return {document.source_path: document.source_hash for document in self.documents}


def load_policy_corpus(source_dir: Path) -> PolicyCorpus:
    paths = sorted(source_dir.rglob("*.md"))
    if not paths:
        raise PolicyDocumentError("No Markdown policy documents were found in POLICY_SOURCE_DIR.")
    documents: list[PolicyDocument] = []
    for path in paths:
        try:
            raw = path.read_bytes()
            source = raw.decode("utf-8")
            match = re.fullmatch(r"---\r?\n(.*?)\r?\n---(?:\r?\n|$)(.*)", source, re.S)
            if match is None:
                raise ValueError("Missing JSON front matter.")
            metadata = PolicyMetadata.model_validate(
                json.loads(match[1], object_pairs_hook=_unique)
            )
            sections = _sections(match[2])
            documents.append(
                PolicyDocument(
                    metadata=metadata,
                    source_path=path.relative_to(source_dir).as_posix(),
                    source_hash=sha256(raw).hexdigest(),
                    sections=sections,
                )
            )
        except (OSError, ValueError):
            raise PolicyDocumentError(
                f"Invalid policy document {path.name}; check front matter, headings, and metadata."
            ) from None
    _validate_relationships(documents)
    return PolicyCorpus(tuple(documents))


def split_policy_corpus(corpus: PolicyCorpus, config: ChunkingConfig) -> tuple[PolicyChunk, ...]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size,
        chunk_overlap=config.chunk_overlap,
        length_function=estimate_tokens,
        separators=["\n\n", "\n", " ", ""],
        keep_separator="start",
        strip_whitespace=False,
    )
    chunks: list[PolicyChunk] = []
    for document in corpus.documents:
        for section in document.sections:
            for ordinal, text in enumerate(splitter.split_text(section.text)):
                if not text.strip():
                    continue
                identity = (
                    f"{document.metadata.document_key}#{section.section_id}:{ordinal}:"
                    f"{sha256(text.encode('utf-8')).hexdigest()}"
                )
                chunks.append(
                    PolicyChunk(
                        chunk_id="policy_" + sha256(identity.encode("utf-8")).hexdigest(),
                        metadata=document.metadata,
                        source_path=document.source_path,
                        section_id=section.section_id,
                        heading=section.heading,
                        ordinal=ordinal,
                        text=text,
                    )
                )
    if not chunks:
        raise PolicyDocumentError("The policy corpus contains no usable passages.")
    return tuple(chunks)


def estimate_tokens(text: str) -> int:
    """Download-free estimate, not the remote model's exact tokenizer.

    Count CJK characters, words and punctuation, with a UTF-8 byte-size floor.
    Default chunks remain at most roughly 2,400 bytes, below the adapter's
    conservative 8,192-byte input guard. Oversized paragraphs split recursively.
    """
    units = len(re.findall(r"[\u3400-\u9fff]|[^\W_]+|[^\w\s]", text))
    return max(units, math.ceil(len(text.encode("utf-8")) / 4))


def _sections(body: str) -> tuple[PolicySection, ...]:
    headings = list(re.finditer(r"^##[ \t]+(.+?)[ \t]*\r?$", body, re.M))
    if not headings:
        raise ValueError("Policy clauses require level-two headings.")
    preamble = body[: headings[0].start()]
    if any(line.strip() and not line.startswith("# ") for line in preamble.splitlines()):
        raise ValueError("Policy clauses must appear under a level-two heading.")
    result: list[PolicySection] = []
    for position, match in enumerate(headings):
        end = headings[position + 1].start() if position + 1 < len(headings) else len(body)
        heading = match[1].strip()
        if not body[match.end() : end].strip():
            raise ValueError("Policy sections must include clause text, not just a heading.")
        slug = re.sub(r"[^\w]+", "-", unicodedata.normalize("NFKC", heading).casefold()).strip("-")
        if not slug:
            raise ValueError("Policy section headings must contain letters or numbers.")
        result.append(
            PolicySection(section_id=slug, heading=heading, text=body[match.start() : end])
        )
    if len({section.section_id for section in result}) != len(result):
        raise ValueError("Policy section IDs must be unique within a document.")
    return tuple(result)


def _validate_relationships(documents: list[PolicyDocument]) -> None:
    document_keys = {document.metadata.document_key for document in documents}
    if len(document_keys) != len(documents):
        raise PolicyDocumentError("Policy IDs and versions must be unique within the corpus.")
    section_keys = {
        f"{document.metadata.document_key}#{section.section_id}"
        for document in documents
        for section in document.sections
    }
    for document in documents:
        metadata = document.metadata
        local = {section.section_id for section in document.sections}
        if any(
            target not in document_keys or target == metadata.document_key
            for target in metadata.overrides
        ):
            raise PolicyDocumentError(
                "Policy override references must name another existing version."
            )
        if any(
            target not in document_keys or target == metadata.document_key
            for target in metadata.conflicts_with
        ):
            raise PolicyDocumentError(
                "Declared conflicts must name another existing policy version."
            )
        if any(key not in local for key in metadata.related_sections):
            raise PolicyDocumentError("Related-section metadata names a missing local section.")
        if any(
            target not in section_keys
            for targets in metadata.related_sections.values()
            for target in targets
        ):
            raise PolicyDocumentError("A related policy section reference cannot be resolved.")
    graph = {document.metadata.document_key: document.metadata.overrides for document in documents}
    visited: set[str] = set()

    def visit(key: str, active: set[str]) -> None:
        if key in active:
            raise PolicyDocumentError("Policy override references must not form cycles.")
        if key in visited:
            return
        for target in graph[key]:
            visit(target, active | {key})
        visited.add(key)

    for key in graph:
        visit(key, set())


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate metadata key.")
        result[key] = value
    return result
