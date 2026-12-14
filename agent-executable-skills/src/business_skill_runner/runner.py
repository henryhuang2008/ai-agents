"""Run a business review with the agent and assemble its audit."""

from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import time

from business_skill_runner.agent.workflow import run_agent
from business_skill_runner.config import PROJECT_ROOT, ConfigurationError
from business_skill_runner.mcp_client import connect_business_data
from business_skill_runner.policy.checks import DEFINITIONS
from business_skill_runner.policy.tools import PolicyTools


async def run(settings, *, company_id, request, skill_name=None, review_on=None):
    if not request or not request.strip():
        raise ConfigurationError("Provide a business request for the agent.")
    if skill_name is not None and skill_name not in DEFINITIONS:
        raise ConfigurationError("Unknown skill.")
    settings.require_llm()

    started = time.monotonic()
    async with connect_business_data(str(settings.mcp_sse_url), company_id) as connection:
        policies = PolicyTools(connection, review_on=review_on)
        answer, calls, usage = await run_agent(settings, connection, policies, request, forced_skill=skill_name)
        refs = {entry["evidence_ref"] for entry in policies.evaluations}
        snapshots = [connection.resolve_evidence(ref) for ref in sorted(refs)]
        selected = answer["skill_name"]
        hashes = {}
        if selected:
            folder = PROJECT_ROOT / "skills" / selected
            for source in [folder / "SKILL.md", folder / "references/policy.md"]:
                hashes[str(source.relative_to(PROJECT_ROOT))] = hashlib.sha256(source.read_bytes()).hexdigest()
        try:
            git = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT,
                capture_output=True, text=True, timeout=3,
            )
            revision = git.stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            revision = None
        return {
            "run_id": connection.run_id,
            "executed_at": datetime.now(UTC).isoformat(),
            "mode": "agent",
            "company_id": company_id,
            "policy_version": DEFINITIONS[selected].version if selected else None,
            **answer,
            "audit": {
                "model": {"provider": settings.llm_provider, "model": settings.llm_model},
                "evidence": snapshots,
                "lookups": connection.events,
                "evaluations": policies.evaluations,
                "agent_tool_calls": calls,
                "model_usage": usage,
                "skill_hashes": hashes,
                "git_revision": revision,
                "duration_seconds": round(time.monotonic() - started, 3),
            },
        }


def save_result(value, output=None):
    root = (PROJECT_ROOT / "runs").resolve()
    target = Path(output) if output else root / (value["run_id"] + ".json")
    if not target.is_absolute():
        target = PROJECT_ROOT / target
    target = target.resolve()
    if not target.is_relative_to(root) or target == root:
        raise ConfigurationError("The output path must name a file inside the project's runs/ directory.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target
