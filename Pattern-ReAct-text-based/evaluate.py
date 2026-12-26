"""Run/Debug evaluations from an IDE; edit constants, never process arguments."""

from pathlib import Path

from react_support.config import PROJECT_ROOT
from react_support.evaluation.runner import EvaluationOptions, review_report, run_evaluation

MODE = "offline"
CASE_IDS: tuple[str, ...] = ()  # Empty means all cases in offline mode.
REPETITIONS = 1
OUTPUT_DIR = PROJECT_ROOT / ".local/evaluations"
# Live example: MODE="live", CASE_IDS=("cn-defect-offer", "older-audio-denial"),
# REPETITIONS=2. Live mode needs the selected chat provider's settings.
LIVE_PAUSE_SECONDS = 60
ALLOW_LIVE_SIMULATED_WRITES = False
REVIEW_REPORT_PATH: Path | None = None
REVIEWS_PATH: Path | None = None


def main() -> None:
    try:
        if REVIEW_REPORT_PATH is not None or REVIEWS_PATH is not None:
            if REVIEW_REPORT_PATH is None or REVIEWS_PATH is None:
                raise ValueError("Set both review paths before applying reviews.")
            print("Reviewed report:", review_report(REVIEW_REPORT_PATH, REVIEWS_PATH))
            return
        result = run_evaluation(
            EvaluationOptions(
                mode=MODE,
                case_ids=CASE_IDS,
                repetitions=REPETITIONS,
                output_dir=OUTPUT_DIR,
                live_pause_seconds=LIVE_PAUSE_SECONDS,
                allow_live_simulated_writes=ALLOW_LIVE_SIMULATED_WRITES,
            ),
            progress=lambda message: print(message, flush=True),
        )
        counts = {
            name: sum(case.outcome == name for case in result.report.cases)
            for name in ("passed", "failed", "needs_review", "skipped")
        }
        print("Results:", counts)
        print("Report:", result.report_path)
        print("Semantic review template:", result.review_template_path)
        print("Policy answers need review; scripted results do not measure live model quality.")
        if counts["failed"]:
            raise SystemExit(1)
    except Exception as exc:
        print(
            "Evaluation could not complete:", type(exc).__name__, "Check settings and report paths."
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
