"""Run the opt-in synthetic maintenance evaluation from the IDE."""

import asyncio
import json
from collections import defaultdict
from dataclasses import asdict
from statistics import mean
from time import perf_counter

from graph_rag.config import QueryFilters, RetrievalOptions, Settings
from graph_rag.llm.deepseek import DeepSeekClient
from graph_rag.llm.embeddings import BailianEmbedding
from graph_rag.retrieval.answering import format_answer, generate_answer, retrieve
from graph_rag.retrieval.hybrid import search_passages
from graph_rag.storage.cache import write_record
from graph_rag.storage.elasticsearch import create_elasticsearch_client
from graph_rag.storage.generations import CorpusError, resolve_snapshot, snapshot_control

INDEX_PREFIX = "rag"
GENERATE_ANSWERS = True
METHODS = ("keyword", "vector", "hybrid", "hybrid_graph")
EVIDENCE_LIMIT = 6
EVIDENCE_BUDGET = 6000


def matches(item, expected):
    return (
        item.source == expected["source"] and expected["phrase"].casefold() in item.body.casefold()
    )


def retrieval_scores(evidence, expected):
    if not expected:
        return {"recall": None, "mrr": None}
    found = [any(matches(item, target) for item in evidence) for target in expected]
    first = next(
        (
            rank
            for rank, item in enumerate(evidence, 1)
            if any(matches(item, target) for target in expected)
        ),
        None,
    )
    return {"recall": sum(found) / len(found), "mrr": 1 / first if first else 0.0}


def answer_scores(answer, retrieval, fixture):
    text = "\n".join(claim.text for claim in answer.claims).casefold()
    required = {
        requirement: any(option.casefold() in text for option in requirement.split("|"))
        for requirement in fixture["required"]
    }
    forbidden = [phrase for phrase in fixture["forbidden"] if phrase.casefold() in text]
    citations = {label for claim in answer.claims for label in claim.citations}
    selected = [item for item in retrieval.evidence if item.label in citations]
    citation_scores = retrieval_scores(selected, fixture["evidence"])
    status_ok = answer.status == ("answered" if fixture["evidence"] else "insufficient")
    return {
        "passed_heuristic": status_ok and all(required.values()) and not forbidden,
        "status": answer.status,
        "required_terms": required,
        "forbidden_terms": forbidden,
        "cited_evidence_recall": citation_scores["recall"],
        "citation_labels_valid": citations.issubset({item.label for item in retrieval.evidence}),
        "rendered": format_answer(answer, retrieval),
        "claims": [claim.model_dump() for claim in answer.claims],
    }


async def evaluate(settings, fixtures):
    settings.validate_for_question()
    results = []
    async with create_elasticsearch_client(settings) as elastic:
        snapshot = await resolve_snapshot(elastic, INDEX_PREFIX)
        control = await snapshot_control(elastic, snapshot, settings)
        if control["namespace"] != "maintenance-synthetic":
            raise CorpusError("Evaluation requires the synthetic maintenance corpus")
        with BailianEmbedding(settings) as embedder, DeepSeekClient(settings) as deepseek:
            for fixture in fixtures:
                started = perf_counter()
                question = fixture["question"]
                options = RetrievalOptions(
                    mode=fixture["mode"],
                    filters=QueryFilters(**fixture["filters"]),
                    graph_hops=2,
                    evidence_chunk_limit=EVIDENCE_LIMIT,
                    evidence_token_budget=EVIDENCE_BUDGET,
                    evidence_chunks_per_source=3,
                )
                vector = embedder.get_query_embedding(question)
                lexical, dense = await search_passages(elastic, snapshot, question, vector, options)
                retrievals = {}
                for method in METHODS:
                    method_start = perf_counter()
                    retrieved = await retrieve(
                        elastic,
                        snapshot,
                        question,
                        vector,
                        options,
                        method=method,
                        lexical=lexical,
                        dense=dense,
                    )
                    retrievals[method] = {
                        **retrieval_scores(retrieved.evidence, fixture["evidence"]),
                        "elapsed_ms": round((perf_counter() - method_start) * 1000),
                        "context_bytes": retrieved.diagnostics["context_bytes"],
                        "evidence": [asdict(item) for item in retrieved.evidence],
                        "graph_paths": retrieved.diagnostics["graph_paths"],
                    }
                    if GENERATE_ANSWERS and (
                        method == "hybrid_graph" or fixture["answer_all_methods"]
                    ):
                        before = dict(deepseek.usage)
                        answer = generate_answer(deepseek, question, retrieved)
                        retrievals[method]["answer"] = answer_scores(answer, retrieved, fixture)
                        retrievals[method]["prompt_tokens"] = deepseek.usage.get(
                            "prompt_tokens", 0
                        ) - before.get("prompt_tokens", 0)
                results.append(
                    {
                        "id": fixture["id"],
                        "mode": fixture["mode"],
                        "question": question,
                        "expected": fixture["evidence"],
                        "methods": retrievals,
                        "elapsed_ms": round((perf_counter() - started) * 1000),
                    }
                )
                print(f"Evaluated {fixture['id']}", flush=True)
            usage = {"bailian": embedder.usage, "deepseek": deepseek.usage}
    aggregates = defaultdict(dict)
    for method in METHODS:
        records = [result["methods"][method] for result in results]
        for metric in ("recall", "mrr", "context_bytes", "elapsed_ms"):
            values = [record[metric] for record in records if record[metric] is not None]
            aggregates[method][metric] = round(mean(values), 3) if values else None
        answers = [record["answer"] for record in records if "answer" in record]
        aggregates[method]["answer_checks"] = {
            "passed": sum(item["passed_heuristic"] for item in answers),
            "count": len(answers),
        }
    return {
        "generation": snapshot.generation,
        "embedding": control["embedding"],
        "deepseek_model": settings.deepseek_model,
        "evidence_limit": EVIDENCE_LIMIT,
        "evidence_budget_bytes": EVIDENCE_BUDGET,
        "usage": usage,
        "summary": dict(aggregates),
        "cases": results,
    }


def main():
    settings = Settings()
    directory = settings.project_root / "evaluation"
    fixtures = json.loads((directory / "fixtures/maintenance.json").read_text(encoding="utf-8"))
    report = asyncio.run(evaluate(settings, fixtures))
    target = directory / "results" / f"{report['generation']}.json"
    write_record(target, report)
    print(json.dumps(report["summary"], indent=2))
    print(f"Detailed results saved to {target}")


if __name__ == "__main__":
    main()
