import json
from pathlib import Path

from support_assistant.evaluation.evaluation import load_cases


root = Path(__file__).resolve().parents[1]
cases = load_cases(root / "data" / "evaluation" / "cases.json")
traffic = [
    {
        "request_id": f"synthetic-{index + 1}",
        "session_id": f"session-synthetic-{(index % 5) + 1}",
        "user_id": "user-a" if index % 2 == 0 else "user-b",
        "question": case["question"],
    }
    for index, case in enumerate(cases)
]
output = root / "artifacts" / "experiments"
output.mkdir(parents=True, exist_ok=True)
(output / "synthetic-traffic.json").write_text(json.dumps(traffic, indent=2), encoding="utf-8")
print(f"Generated {len(traffic)} bounded synthetic requests.")
