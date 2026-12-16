import json
from pathlib import Path

from support_assistant.evaluation.evaluation import evaluate_case, load_cases
from support_assistant.retrieval.index import LocalIndex, deterministic_embed, load_documents


root = Path(__file__).resolve().parents[1]
documents = load_documents(root / "data" / "knowledge")
index = LocalIndex(documents, deterministic_embed, "deterministic-local", 256)

results = []
for case in load_cases(root / "data" / "evaluation" / "cases.json"):
    retrieved = index.search(case["question"], limit=3)
    answer = retrieved[0]["excerpt"] if retrieved and retrieved[0]["score"] >= 0 else "I cannot verify this."
    results.append(evaluate_case(case, answer, retrieved))

summary = {
    "cases": len(results),
    "grounded": sum(result["grounded"] for result in results),
    "source_presence": sum(result["source_presence"] for result in results),
    "structure_valid": sum(result["structure_valid"] for result in results),
    "results": results,
}
output = root / "artifacts" / "experiments"
output.mkdir(parents=True, exist_ok=True)
(output / "baseline.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps({key: value for key, value in summary.items() if key != "results"}, indent=2))
