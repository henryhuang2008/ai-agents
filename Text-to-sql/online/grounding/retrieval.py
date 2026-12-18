"""Retrieve authorized schema context from the persisted profile index."""

from collections import Counter, defaultdict, deque
from dataclasses import replace
from itertools import combinations
import json
import math
from pathlib import Path
import re

from llama_index.core import StorageContext, load_index_from_storage
from llama_index.core.indices.vector_store.retrievers import VectorIndexRetriever
from llama_index.core.schema import QueryBundle

from settings import OnlineSettings
from .artifacts import CatalogArtifactError, fingerprint, read_published_catalog
from .bailian import BailianConfig, BailianQueryEmbedding, ProviderError, valid_vector
from .live_access import AccessCheckError, authorize_profile
from .rules import early_outcome
from workflow.budget import BudgetExceeded


STOP_WORDS = set(
    "a an and are as at be by did do does for from had has have how i in is it me of on or per "
    "please show the to was were what when where which who with would were during more than one "
    "all each highest most top many five".split()
)
GRAIN_EXCLUSION = re.compile(
    r"\b(?:not|rather than|instead of|without)\s+(?:the\s+)?([a-z][\w-]*(?:\s+[a-z][\w-]*){0,2})\s+(?:grain|grouping|aggregation)\b",
    re.IGNORECASE,
)
GRAIN_REQUEST = re.compile(r"\b(?:use|at|on|per|with|in)\s+(?:the\s+)?([a-z][\w-]*(?:\s+[a-z][\w-]*)?)\s+grain\b", re.IGNORECASE)


def words(value: str) -> set[str]:
    terms = set()
    for token in re.findall(r"[^\W_]+", value.casefold()):
        if token in STOP_WORDS or len(token) < 2 or token.isdigit():
            continue
        if len(token) > 4 and token.endswith("ies"):
            token = token[:-3] + "y"
        elif len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        terms.add(token)
    return terms


def rank_hits(question: str, hits, document_objects: dict, *, objects=None, semantic_floor: float = 0.45) -> list[dict]:
    excluded_grain = set().union(*(words(match.group(1)) for match in GRAIN_EXCLUSION.finditer(question)))
    ranking_question = GRAIN_EXCLUSION.sub(" ", question)
    requested_grain = set().union(*(words(match.group(1)) for match in GRAIN_REQUEST.finditer(ranking_question)))
    question_terms = words(ranking_question)
    similarities = {}
    lexical_terms = defaultdict(set)
    for hit in hits:
        object_id = document_objects.get(hit.node.node_id)
        if object_id is None or hit.node.metadata.get("object_id") != object_id:
            raise CatalogArtifactError("Retrieved node does not belong to the authorized index selection")
        if hit.score is not None and math.isfinite(hit.score):
            similarities[object_id] = max(similarities.get(object_id, -1.0), hit.score)
        if objects is None:
            lexical_terms[object_id].update(words(hit.node.get_content()))
        else:
            # Per-profile guidance appears in every embedding document. Use object-specific
            # business definitions and column names to distinguish reporting grains lexically.
            obj = objects[object_id]
            business = obj["business"]
            text = json.dumps({"name": obj["id"], "columns": obj["columns"], "business": business}, ensure_ascii=False)
            lexical_terms[object_id] = words(text)

    ranks = []
    term_frequency = Counter(
        term
        for terms in lexical_terms.values()
        for term in terms
    )
    weights = {term: 2 if term_frequency[term] == 1 else 1 for term in question_terms}
    grains = {name: words(objects[name]["business"].get("grain") or "") for name in similarities} if objects else {}
    grain_candidates = set(similarities)
    if excluded_grain and grains:
        preferred = {name for name, grain in grains.items() if not grain & excluded_grain and requested_grain <= grain}
        grain_candidates = preferred or ({name for name, grain in grains.items() if requested_grain <= grain}
                                          if requested_grain else set())
    for object_id, semantic in similarities.items():
        if object_id not in grain_candidates:
            continue
        shared = question_terms & lexical_terms[object_id]
        lexical = sum(weights[term] for term in shared) / max(sum(weights.values()), 1)
        grain = grains.get(object_id, set())
        grain_match = len(question_terms & grain) / max(len(grain), 1)
        if semantic >= semantic_floor or (question_terms and len(shared) >= min(2, len(question_terms))):
            ranks.append({"object": object_id, "score": 0.55 * semantic + 0.35 * lexical + 0.10 * grain_match,
                          "semantic": semantic, "lexical": lexical, "grain_match": grain_match})
    return sorted(ranks, key=lambda candidate: (-candidate["score"], candidate["object"]))


def shortest_paths(graph: dict, source: str, target: str, depth_limit: int = 4) -> list:
    queue = deque([(source, (source,), ())])
    best_depth = {source: 0}
    shortest = []
    while queue:
        vertex, visited, edges = queue.popleft()
        depth = len(edges)
        if shortest and depth > len(shortest[0][1]):
            break
        if vertex == target:
            shortest.append((visited, edges))
            if len(shortest) == 2:
                break
        elif depth < depth_limit:
            for following, edge_id in graph.get(vertex, []):
                if following not in visited and depth + 1 <= best_depth.get(following, depth + 1):
                    best_depth[following] = depth + 1
                    queue.append((following, (*visited, following), (*edges, edge_id)))
    return shortest


def expand_join_paths(objects: dict, relationships: list, seeds: list[str]) -> tuple[set, list, list, bool]:
    """Expand approved shortest paths, retaining bridge objects and detecting ambiguity."""
    graph = defaultdict(list)
    edges = {}
    for edge in sorted(relationships, key=lambda item: item["id"]):
        start, end = edge["from_object"], edge["to_object"]
        if start in objects and end in objects:
            graph[start].append((end, edge["id"]))
            graph[end].append((start, edge["id"]))
            edges[edge["id"]] = edge

    seeds = list(dict.fromkeys(seeds))
    if not seeds:
        return set(), [], [], False
    selected = {seeds[0]}
    used = set()
    disconnected = []
    connected = []
    for target in seeds[1:]:
        paths = shortest_paths(graph, seeds[0], target)
        if len(paths) > 1:
            return selected, [], disconnected, True
        if not paths:
            disconnected.append(target)
            continue
        vertices, path_edges = paths[0]
        connected.append(target)
        selected.update(vertices)
        used.update(path_edges)
    for left, right in combinations(connected, 2):
        paths = shortest_paths(graph, left, right)
        if len(paths) > 1:
            return selected, [], disconnected, True
        if paths:
            vertices, path_edges = paths[0]
            selected.update(vertices)
            used.update(path_edges)

    return selected, [edges[edge_id] for edge_id in sorted(used)], disconnected, False


def _explicit_object_mention(question: str, obj: dict) -> bool:
    normalized = re.sub(r"[_\W]+", " ", question.casefold()).strip()
    return _normalized_object_mention(normalized, obj)


def _normalized_object_mention(normalized: str, obj: dict) -> bool:
    def normalize(value):
        return re.sub(r"[_\W]+", " ", value.casefold()).strip()

    business = obj["business"]
    phrases = [obj["id"].replace(".", " "), obj["name"], *business["synonyms"], *business["metrics"]]
    return any(
        re.search(rf"\b{re.escape(normalize(phrase))}\b", normalized)
        for phrase in phrases if phrase.strip()
    )


def _explicit_object_mentions(question: str, objects: dict, names=None) -> set[str]:
    normalized = re.sub(r"[_\W]+", " ", question.casefold()).strip()
    candidate_names = names if names is not None else objects
    return {name for name in candidate_names if _normalized_object_mention(normalized, objects[name])}


def _retrieve_ranks(question, settings, published, initial, config, top_k, embedding, budget, result, outcome):
    if budget:
        config = replace(config, timeout=budget.reserve(config.timeout), retries=0)
    owns_embedding = embedding is None
    embedding = embedding if embedding is not None else BailianQueryEmbedding(config)
    try:
        profile_manifest = published.manifest["profiles"][settings.profile]
        document_objects = profile_manifest["document_objects"]
        allowed_documents = {node_id: name for node_id, name in document_objects.items() if name in initial["objects"]}
        if not allowed_documents:
            return None, outcome("index_unavailable", "no_eligible_documents", "The authorized objects have no compatible index documents. Run offline/main.py.")
        storage = StorageContext.from_defaults(persist_dir=str(published.directory / profile_manifest["index_directory"]))
        index = load_index_from_storage(storage, embed_model=embedding)
        vectors = index.vector_store.data.embedding_dict
        if set(vectors) != set(document_objects) or not all(valid_vector(vector, config.dimensions) for vector in vectors.values()):
            raise CatalogArtifactError("Persisted index vectors are inconsistent with the manifest")

        query_vector = embedding.get_query_embedding(question)
        if not valid_vector(query_vector, config.dimensions):
            raise ProviderError("The query embedding has invalid dimensions or values.")
        retriever = VectorIndexRetriever(index=index, embed_model=embedding,
                                         similarity_top_k=min(len(allowed_documents), max(12, top_k * 4)),
                                         node_ids=list(allowed_documents))
        hits = retriever.retrieve(QueryBundle(query_str=question, embedding=query_vector))
        ranks = rank_hits(question, hits, allowed_documents, objects=initial["objects"])
        return ranks, None
    except BudgetExceeded:
        raise
    except ProviderError as exc:
        return None, outcome("provider_failure", "embedding_failed", str(exc))
    except (CatalogArtifactError, OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        return None, outcome("index_unavailable", "index_read_failed", f"Unable to use the published profile index. Run offline/main.py. ({type(exc).__name__})")
    finally:
        result["embedding_tokens"] = getattr(embedding, "token_usage", 0)
        if budget:
            budget.embedding_tokens += result["embedding_tokens"]
            budget.embedding_usage_responses += int(result["embedding_tokens"] > 0)
        if owns_embedding:
            embedding.close()


def _select_context(question, settings, published, context, initial, current, ranks, top_k, result, outcome):
    objects = {name: obj for name, obj in current["objects"].items() if name in initial["objects"]}
    result["withheld_count"] = len(context["objects"]) - len(objects)
    relationships = [edge for edge in current["relationships"] if edge["from_object"] in objects and edge["to_object"] in objects]
    ranks = [rank for rank in ranks if rank["object"] in objects][:top_k]
    result["candidates"] = [{key: round(value, 4) if isinstance(value, float) else value for key, value in rank.items()} for rank in ranks]
    if not ranks:
        if result["withheld_count"]:
            return outcome("denied", "context_withheld", "Relevant approved context may have changed or lost access. Refresh the offline catalog.")
        return outcome("unsupported", "insufficient_context", "I could not match this question to the approved reporting context.")

    best = ranks[0]["score"]
    seeds = [rank["object"] for rank in ranks if best - rank["score"] <= 0.18]
    selected, joins, disconnected, ambiguous = expand_join_paths(objects, relationships, seeds)
    if ambiguous:
        return outcome("clarification", "ambiguous_join", "Several approved join paths match. How should these records be related?")
    explicit_mentions = _explicit_object_mentions(question, objects, [*disconnected, seeds[0]])
    if any(name in explicit_mentions for name in disconnected) and seeds[0] in explicit_mentions:
        return outcome("clarification", "unconnected_metrics", "The requested reporting subjects have no approved join path. Which metric should I answer first?")

    # Retain close, independent alternatives when the question does not clearly identify
    # one reporting object. The generator may select one; the SQL policy still prohibits
    # joins without an approved relationship.
    alternatives = [rank["object"] for rank in ranks if rank["object"] in disconnected
                    and best - rank["score"] <= 0.05 and seeds[0] not in explicit_mentions]
    selected.update(alternatives)

    selected_context = {
        "profile": settings.profile,
        "catalog_version": published.version,
        "source_catalog_version": published.manifest["source_catalog_version"],
        "objects": {name: objects[name] for name in sorted(selected)},
        "relationships": joins,
        "independent_alternatives": alternatives,
        "guidance": current["guidance"] if not result["withheld_count"] else [],
    }
    result["context"] = {**selected_context, "context_fingerprint": fingerprint(selected_context)}
    return outcome("ready")


def ground_question(
    question: str, settings: OnlineSettings, catalog_dir: Path, *, top_k: int = 3,
    max_age_seconds: int = 86400, embedding=None, budget=None, clarified=False,
) -> dict:
    """Resolve one question to a profile-scoped context for future SQL generation."""
    result = {
        "profile": settings.profile, "catalog_version": None, "status": None, "reason": None,
        "message": None, "candidates": [], "withheld_count": 0, "context": None, "embedding_tokens": 0,
    }

    def outcome(status, reason=None, message=None):
        return {**result, "status": status, "reason": reason, "message": message}

    question = question.strip()
    if not question or not words(question):
        return outcome("clarification", "empty_question", "Which business metric or reporting subject would you like to analyze?")
    if not 1 <= top_k <= 10:
        raise ValueError("TOP_K must be between 1 and 10.")
    try:
        published = read_published_catalog(catalog_dir, max_age_seconds=max_age_seconds)
    except CatalogArtifactError as exc:
        return outcome("index_unavailable", "catalog_unavailable", f"{exc}. Run offline/main.py to prepare compatible indexes.")

    result["catalog_version"] = published.version
    context = published.catalog["profiles"].get(settings.profile)
    if context is None:
        return outcome("denied", "unknown_profile", "No indexed catalog is available for this access profile.")
    try:
        config = BailianConfig.from_settings(settings)
    except ValueError as exc:
        return outcome("configuration_error", "embedding_configuration", str(exc))
    if published.manifest.get("embedding") != config.index_metadata():
        return outcome("index_unavailable", "incompatible_embeddings", "The current embedding settings are incompatible with the active index. Run offline/main.py.")
    if len(question.encode("utf-8")) > config.max_input_bytes:
        return outcome("clarification", "input_limit", "The question exceeds the configured input length. Please shorten it.")

    try:
        initial = authorize_profile(settings, published, context, timeout=budget.remaining() if budget else 10)
    except AccessCheckError as exc:
        return outcome("access_unavailable", "authorization_check_failed", str(exc))
    result["withheld_count"] = initial["withheld_count"]
    if not initial["objects"]:
        return outcome("denied", "no_eligible_objects", "No current approved reporting objects are available. Run offline/main.py if the schema changed.")

    early = early_outcome(question, settings.profile, clarified=clarified)
    if early:
        return outcome(*early)

    ranks, error = _retrieve_ranks(question, settings, published, initial, config, top_k, embedding, budget, result, outcome)
    if error is not None:
        return error

    try:
        current = authorize_profile(settings, published, context, timeout=budget.remaining() if budget else 10)
    except AccessCheckError as exc:
        return outcome("access_unavailable", "authorization_check_failed", str(exc))
    return _select_context(question, settings, published, context, initial, current, ranks, top_k, result, outcome)
