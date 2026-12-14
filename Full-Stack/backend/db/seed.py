import argparse
import json
from pathlib import Path

from app.core.config import ROOT, get_settings
from db.seeding import SCENARIOS, read_scenario, seed_scenario
from db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load isolated demo telemetry; never deletes investigations"
    )
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all", action="store_true", help="Select all three demo scenarios")
    scope.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--source", type=Path, default=ROOT / "data/scenarios")
    parser.add_argument(
        "--reset", action="store_true", help="Replace telemetry only in selected demo datasets"
    )
    args = parser.parse_args()
    if get_settings().app_env != "development":
        parser.exit(1, "Demo seeding is allowed only in APP_ENV=development.\n")
    selected = SCENARIOS if args.all else (args.scenario,)
    failed = False
    for slug in selected:
        try:
            scenario = read_scenario(args.source / slug / "scenario.json")
            if scenario.slug != slug:
                raise ValueError("Scenario slug does not match the selected source directory")
            with SessionLocal.begin() as db:
                report = seed_scenario(db, scenario, reset=args.reset)
            print(report.model_dump_json())
        except (OSError, ValueError) as exc:
            failed = True
            # Validation messages can include source content; keep CLI diagnostics bounded.
            print(
                json.dumps(
                    {
                        "slug": slug,
                        "status": "error",
                        "error": type(exc).__name__,
                        "message": str(exc).splitlines()[0][:200],
                    }
                )
            )
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
