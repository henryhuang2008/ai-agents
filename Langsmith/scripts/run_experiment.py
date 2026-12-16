import json
from pathlib import Path

from langsmith import Client
from langsmith.evaluation import evaluate

from support_assistant.config.settings import ConfigurationError, load_settings
from support_assistant.retrieval.index import LocalIndex, deterministic_embed, load_documents


root = Path(__file__).resolve().parents[1]
settings = load_settings()
if not settings.langsmith_api_key:
    raise ConfigurationError("LANGSMITH_API_KEY is required to run the experiment.")

documents = load_documents(root / "data" / "knowledge")
index = LocalIndex(documents, deterministic_embed, "deterministic-local", 256)

def target(inputs: dict) -> dict:
    retrieved = index.search(inputs["question"], limit=3)
    return {
        "answer": retrieved[0]["excerpt"] if retrieved else "I cannot verify this.",
        "source_ids": [item["document_id"] for item in retrieved],
    }

def grounded(outputs: dict, reference_outputs: dict) -> dict:
    expected = set(reference_outputs["source_ids"])
    actual = set(outputs["source_ids"])
    return {"key": "groundedness", "score": float(not expected or bool(expected & actual))}

client = Client(api_key=settings.langsmith_api_key.get_secret_value())
evaluate(
    target,
    data="support-assistant-baseline-v1",
    evaluators=[grounded],
    experiment_prefix="support-baseline",
    client=client,
)
