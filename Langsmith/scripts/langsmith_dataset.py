import json
from pathlib import Path

from langsmith import Client

from support_assistant.config.settings import ConfigurationError, load_settings


root = Path(__file__).resolve().parents[1]
settings = load_settings()
if not settings.langsmith_api_key:
    raise ConfigurationError("LANGSMITH_API_KEY is required to upload a dataset.")

client = Client(api_key=settings.langsmith_api_key.get_secret_value())
cases = json.loads((root / "data" / "evaluation" / "cases.json").read_text(encoding="utf-8"))

dataset_name = "support-assistant-baseline-v1"
dataset = client.create_dataset(
    dataset_name=dataset_name,
    description="Synthetic support assistant baseline evaluation cases.",
)
for case in cases:
    client.create_example(
        inputs={"question": case["question"]},
        outputs={
            "expected_behavior": case["expected_behavior"],
            "expected_facts": case["expected_facts"],
            "source_ids": case["source_ids"],
        },
        dataset_id=dataset.id,
)
print(f"Uploaded {len(cases)} examples to {dataset_name}.")
