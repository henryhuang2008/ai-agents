"""Retrieve and connect approved catalog objects using LlamaIndex."""

import json
import math
import re
from collections import defaultdict, deque
from itertools import combinations

from llama_index.core import VectorStoreIndex
from llama_index.core.schema import TextNode

from text_to_sql.catalog.snapshot import fingerprint, write_json

from .providers import valid_vector

PREPROCESSING_VERSION = 1
STOP_WORDS = set(
    "a an and are as at be by did do does for from had has have how i in is it of on or per "
    "show the to was were what when where which who with would".split()
)


class IndexNotReady(RuntimeError):
    """An exact match for the current authorized context has not been prepared."""


def words(value):
    tokens = re.findall(r"[^\W_]+", value.casefold())
    terms = set()
    for token in tokens:
        if token in STOP_WORDS or len(token) < 2 or token.isdigit():
            continue
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        terms.add(token)
    return terms


def object_text(obj):
    business = obj["business"]
    lines = [
        f"Object: {obj['id']}",
        f"Description: {business['description'] or ''}",
        f"Grain: {business['grain'] or ''}",
        "Business terms: " + ", ".join(business["synonyms"]),
    ]
    for column in obj["columns"]:
        name = column["name"]
        lines.append(f"Column {name}: {column['type']}. {business['columns'].get(name, '')}")
    for name, metric in sorted(business["metrics"].items()):
        lines.append(f"Metric {name}: {metric['description']} Formula: {metric['formula']}")
    return "\n".join(lines)


def byte_chunks(value, limit):
    """Split by lines where possible, preserving Unicode and deterministic boundaries."""
    block = ""
    for line in value.splitlines(keepends=True):
        if len((block + line).encode("utf-8")) <= limit:
            block += line
            continue
        if block.strip():
            yield block.strip()
        block = ""
        size = 0
        for char in line:
            width = len(char.encode("utf-8"))
            if size + width > limit:
                if block.strip():
                    yield block.strip()
                block, size = "", 0
            block += char
            size += width
    if block.strip():
        yield block.strip()


def shortest_paths(graph, source, target, depth_limit):
    queue = deque([(source, (source,), ())])
    best_depth = {source: 0}
    shortest = []
    while queue:
        vertex, visited, edges = queue.popleft()
        depth = len(edges)
        if vertex == target:
            if not shortest or depth == len(shortest[0][1]):
                shortest.append((visited, edges))
                if len(shortest) == 2:
                    break
            continue
        if depth == depth_limit or shortest:
            continue
        for following, edge_id in graph.get(vertex, []):
            if following not in visited and depth + 1 <= best_depth.get(following, depth + 1):
                best_depth[following] = depth + 1
                queue.append((following, (*visited, following), (*edges, edge_id)))
    return shortest


def expand_bridges(context, seeds, depth_limit=4):
    graph = defaultdict(list)
    edges = {}
    for edge in sorted(context["relationships"], key=lambda item: item["id"]):
        start, end = edge["from_object"], edge["to_object"]
        if start not in context["objects"] or end not in context["objects"]:
            continue
        edges[edge["id"]] = edge
        graph[start].append((end, edge["id"]))
        graph[end].append((start, edge["id"]))
    selected = set(seeds)
    linked = set()
    unconnected = []
    for left, right in combinations(seeds, 2):
        paths = shortest_paths(graph, left, right, depth_limit)
        if len(paths) > 1:
            return None
        if not paths:
            unconnected.append([left, right])
            continue
        objects, path_edges = paths[0]
        selected.update(objects)
        linked.update(path_edges)
    return selected, [edges[key] for key in sorted(linked)], unconnected


def match_rule(question, profile, rules, *, clarified=False):
    for rule in rules:
        if clarified and rule["status"] == "clarification":
            continue
        if rule.get("profiles") and profile not in rule["profiles"]:
            continue
        if re.search(rule["pattern"], question, re.IGNORECASE):
            return rule
    return None


def early_outcome(question, profile, rules, *, clarified=False):
    rule = match_rule(question, profile, rules, clarified=clarified)
    return (rule["status"], rule["message"]) if rule else None


class Grounder:
    def __init__(self, embedding, embedding_metadata, cache_directory, rules,
                 *, keyword_weight=0.35, semantic_floor=0.42):
        self.embedding = embedding
        self.embedding_metadata = dict(embedding_metadata)
        self.cache_directory = cache_directory
        self.rules = rules
        self.keyword_weight = keyword_weight
        self.semantic_floor = semantic_floor

    def index_key(self, context):
        return {
            "profile": context["profile"],
            "catalog_version": context["catalog_version"],
            "context_fingerprint": context["context_fingerprint"],
            "preprocessing_version": PREPROCESSING_VERSION,
            "embedding": self.embedding_metadata,
        }

    def documents(self, context):
        limit = self.embedding_metadata["input_byte_limit"]
        return {
            f"{name}#{position}": (name, text)
            for name, obj in sorted(context["objects"].items())
            for position, text in enumerate(byte_chunks(object_text(obj), limit))
        }

    def _cached_vectors(self, path, metadata, documents):
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return None
        if not isinstance(cached, dict) or cached.get("metadata") != metadata:
            return None
        vectors = cached.get("vectors")
        if not isinstance(vectors, dict) or vectors.keys() != documents.keys():
            return None
        if not all(valid_vector(vector, self.embedding_metadata["dimensions"]) for vector in vectors.values()):
            return None
        return vectors

    def prepare(self, context):
        metadata = self.index_key(context)
        identity = fingerprint(metadata)
        path = self.cache_directory / f"{identity}.json"
        documents = self.documents(context)
        cached = self._cached_vectors(path, metadata, documents)
        if cached is None:
            vectors = self.embedding.get_text_embedding_batch([text for _, text in documents.values()]) if documents else []
            mapped = dict(zip(documents, vectors, strict=True))
            if not all(valid_vector(vector, self.embedding_metadata["dimensions"]) for vector in mapped.values()):
                raise ValueError("Embedding index received vectors with invalid dimensions or values.")
            write_json(path, {"metadata": metadata, "vectors": mapped})
        return {
            **metadata, "index_version": identity, "documents": len(documents),
            "objects": len(context["objects"]), "reused": cached is not None,
        }

    def _rank(self, question, documents, vectors):
        index = VectorStoreIndex(
            [TextNode(id_=key, text=text, embedding=vectors[key]) for key, (_, text) in documents.items()],
            embed_model=self.embedding,
            show_progress=False,
        )
        nodes = index.as_retriever(similarity_top_k=len(documents)).retrieve(question)
        similarities = defaultdict(float)
        for node in nodes:
            name = documents[node.node.node_id][0]
            score = node.score
            if score is not None and math.isfinite(score):
                similarities[name] = max(similarities[name], score)
        question_terms = words(question)
        keyword_terms = defaultdict(set)
        for name, text in documents.values():
            keyword_terms[name].update(words(text))
        ranks = []
        for name, terms in keyword_terms.items():
            shared = len(question_terms & terms)
            lexical = shared / max(len(question_terms), 1)
            semantic = similarities[name]
            if semantic >= self.semantic_floor or shared >= min(2, len(question_terms)):
                score = (1 - self.keyword_weight) * semantic + self.keyword_weight * lexical
                ranks.append((name, score))
        return sorted(ranks, key=lambda item: (-item[1], item[0]))

    def ground(self, context, question, *, top_k=3, clarified=False):
        question = question.strip()
        if not question or len(question.encode("utf-8")) > self.embedding_metadata["input_byte_limit"]:
            raise ValueError("Question is empty or exceeds the configured UTF-8 byte limit.")
        if not 1 <= top_k <= 5:
            raise ValueError("top_k must be between 1 and 5.")
        metadata = self.index_key(context)
        identity = fingerprint(metadata)

        def result(status, message=None, **details):
            return {
                "status": status, "message": message, "profile": context["profile"],
                "catalog_version": context["catalog_version"],
                "context_fingerprint": context["context_fingerprint"],
                "index_version": identity, "embedding": self.embedding_metadata, **details,
            }

        early = early_outcome(question, context["profile"], self.rules, clarified=clarified)
        if early:
            return result(*early)
        if not context["objects"]:
            return result("unsupported", "No approved reporting objects are available for this profile.")
        if not words(question):
            return result("clarification", "Which business metric or reporting subject would you like to analyze?")
        documents = self.documents(context)
        vectors = self._cached_vectors(self.cache_directory / f"{identity}.json", metadata, documents)
        if vectors is None or context.get("active_index_version", identity) != identity:
            raise IndexNotReady("Prepare the index for the current profile and catalog using the index command.")
        ranks = self._rank(question, documents, vectors)
        if not ranks:
            return result("unsupported", "I could not match this question to the approved reporting context.",
                          reason="insufficient_context")

        best = ranks[0][1]
        candidates = [(name, score) for name, score in ranks[:top_k] if best - score <= 0.20]
        expanded = expand_bridges(context, [name for name, _ in candidates])
        if expanded is None:
            return result("clarification", "Several approved join paths match. How should these records be related?")
        selected, relationships, unconnected = expanded
        return result(
            "ready",
            candidates=[{"object": name, "score": round(score, 4)} for name, score in candidates],
            objects={name: context["objects"][name] for name in sorted(selected)},
            relationships=relationships,
            unconnected_candidates=unconnected,
        )
