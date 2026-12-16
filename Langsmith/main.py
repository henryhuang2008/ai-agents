import argparse
import json
import sys
from pathlib import Path

from support_assistant.config.settings import ConfigurationError, load_settings
from support_assistant.observability.tracing import configure_tracing
from support_assistant.retrieval.index import LocalIndex, deterministic_embed, load_documents
from support_assistant.tools.subscription import SyntheticTools
from support_assistant.workflows.support import SupportWorkflow


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Local entry point for the support-assistant learning application."
    )
    parser.add_argument("question", help="The support question to process.")
    parser.add_argument("--session-id", required=True, help="Stable conversation identifier.")
    parser.add_argument("--user-id", required=True, help="Opaque application user identifier.")
    parser.add_argument(
        "--check-deepseek",
        action="store_true",
        help="Validate DeepSeek settings without making an API call.",
    )
    parser.add_argument(
        "--check-bailian",
        action="store_true",
        help="Validate Bailian settings without making an API call.",
    )
    parser.add_argument("--live", action="store_true", help="Call DeepSeek for generation.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        settings = load_settings()
        if args.check_deepseek:
            settings.require_deepseek()
        if args.check_bailian:
            settings.require_bailian()
        configure_tracing(settings)
        if args.live:
            settings.require_deepseek()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    root = Path(__file__).resolve().parent
    documents = load_documents(root / "data" / "knowledge")
    index = LocalIndex(
        documents,
        deterministic_embed,
        embedding_model="deterministic-local",
        dimensions=256,
    )
    tools = SyntheticTools(root / "data" / "fixtures" / "customers.json")
    workflow = SupportWorkflow(
        settings,
        index,
        tools,
        root / "artifacts" / "history",
        live_generation=args.live,
    )
    result = workflow.run(args.question, args.session_id, args.user_id)

    print(
        json.dumps(
            {
                "answer": result["answer"],
                "session_id": result["session_id"],
                "user_id": result["user_id"],
                "environment": result["environment"],
                "model": result["model"],
                "retrieved": [
                    {"document_id": item["document_id"], "score": item["score"]}
                    for item in result["retrieved"]
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
