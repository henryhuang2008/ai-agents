"""Rehearse documented setup in new Compose volumes and ports, preserving the user's stack."""

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reuse-images", action="store_true", help="Use already built local source images"
    )
    parser.add_argument(
        "--browser", action="store_true", help="Also run the deterministic Playwright suite"
    )
    args = parser.parse_args()
    project = "incident-verify-" + uuid.uuid4().hex[:8]
    destination = ROOT / ".local" / "verification" / f"{project}.env"
    result_path = destination.with_suffix(".json")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "backend/scripts/init_env.py"),
            "--output",
            str(destination),
            "--postgres-port",
            "15432",
            "--redis-port",
            "16379",
            "--api-port",
            "18000",
            "--frontend-port",
            "15173",
        ],
        check=True,
    )
    values = {
        key: value
        for line in destination.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
        for key, value in [line.split("=", 1)]
    }
    assert not values["DEEPSEEK_API_KEY"] and values["LANGSMITH_TRACING"] == "false"
    environment = {
        **os.environ,
        **values,
        "APP_ENV_FILE": str(destination),
        "PLAYWRIGHT_BASE_URL": values["FRONTEND_ORIGIN"],
        "E2E_WORKFLOW_FIXTURES": "1",
    }
    environment.pop("LIVE_REPORT_ID", None)
    compose = [
        "docker",
        "compose",
        "--project-name",
        project,
        "--env-file",
        str(destination),
        "-f",
        str(ROOT / "compose.yaml"),
        "-f",
        str(ROOT / "compose.static.yaml"),
    ]
    checks: list[str] = []
    status = "failed"

    def run(label: str, command: list[str], cwd: Path = ROOT) -> None:
        print(f"CHECK: {label}", flush=True)
        subprocess.run(command, cwd=cwd, env=environment, check=True)
        checks.append(label)

    try:
        run(
            "bootstrap",
            compose
            + [
                "up",
                "-d",
                "--no-build" if args.reuse_images else "--build",
                "--wait",
                "--wait-timeout",
                "120",
            ],
        )
        for label, arguments in [
            ("seed", ["db.seed", "--all"]),
            (
                "runbook-ingestion",
                ["ingest.runbooks", "--source", "/workspace/data/runbooks"],
            ),
        ]:
            run(label, compose + ["exec", "-T", "api", "python", "-m", *arguments])
        for label, module in [
            ("read-tools", "tests.smoke.data"),
            ("worker-smoke", "tests.smoke.api"),
        ]:
            run(label, [sys.executable, "-m", module], ROOT / "backend")
        run(
            "migration-round-trip",
            [sys.executable, "-m", "tests.runners.migrations"],
            ROOT / "backend",
        )
        if args.browser:
            npm = "npm.cmd" if os.name == "nt" else "npm"
            run(
                "desktop-mobile-browser",
                [npm, "run", "test:e2e", "--", "--max-failures=1"],
                ROOT / "frontend",
            )
        status = "passed"
    finally:
        # This identifier is generated here, never supplied by the caller.
        assert project.startswith("incident-verify-") and len(project) == 24
        subprocess.run(
            compose + ["down", "--volumes", "--remove-orphans"],
            cwd=ROOT,
            env=environment,
            check=True,
        )
        result_path.write_text(
            json.dumps(
                {
                    "status": status,
                    "checks": checks,
                    "project": project,
                    "provider_keys_configured": False,
                    "tracing_enabled": False,
                    "isolated_volumes_removed": True,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"Verification report: {result_path}", flush=True)


if __name__ == "__main__":
    main()
