"""Run this file in the IDE for tiny Stage 2 checks. No CLI arguments."""

import json
from datetime import UTC, datetime

from graph_rag.compatibility import run_compatibility_checks
from graph_rag.config import Settings

RUN_ELASTICSEARCH = True
RUN_BAILIAN = True
RUN_DEEPSEEK = True
# Explicit smoke-test choice discovered from the current account's model catalog.
# Application workflows still require DEEPSEEK_MODEL to be configured separately.
DEEPSEEK_PROBE_MODEL = "deepseek-flash"


def main() -> None:
    settings = Settings()
    probe_settings = settings.model_copy(
        update={
            "deepseek_model": settings.deepseek_model or DEEPSEEK_PROBE_MODEL,
            "deepseek_timeout_seconds": 20,
            "deepseek_max_retries": 0,
            "deepseek_max_output_tokens": 64,
            "embedding_timeout_seconds": 20,
            "embedding_max_retries": 0,
            "embedding_batch_size": 2,
            "elasticsearch_timeout_seconds": 10,
        }
    )
    results = run_compatibility_checks(
        probe_settings,
        elasticsearch=RUN_ELASTICSEARCH,
        bailian=RUN_BAILIAN,
        deepseek=RUN_DEEPSEEK,
    )
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "checks": [result.to_dict() for result in results],
    }
    output = settings.resolve_path(settings.state_dir) / "stage-2-compatibility.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Local report: {output}")
    if any(result.status == "failed" for result in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
