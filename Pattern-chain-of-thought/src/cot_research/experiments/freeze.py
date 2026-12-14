"""Create and verify immutable experiment snapshots."""
import sys
from importlib.metadata import version
from pathlib import Path

from cot_research.config import ConfigurationError, experiment_config, experiment_config_path
from cot_research.models import Question
from cot_research.storage import digest, now, read_json, write_json


def frozen_files(root: Path) -> dict:
    paths = [experiment_config_path(root), root / "pyproject.toml", *sorted((root / "data/benchmark").rglob("*.json")),
             *sorted((root / "data/processed").glob("*.json")),
             *sorted((root / "data/raw").rglob("*.json")), *sorted((root / "data/raw").rglob("*.html")),
             *sorted((root / "prompts").rglob("*.md")),
             *sorted((root / "src/cot_research").rglob("*.py"))]
    return {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in paths if p.name != "freeze.json"}


def freeze(root: Path) -> dict:
    config = experiment_config(root)
    if config.get("workflow") == "staged":
        from cot_research.experiments.staged.prompt_loader import load_templates
        load_templates(root)
    destination = root / "results" / config["experiment_id"] / "freeze.json"
    if not (root / "data/benchmark/questions.json").exists():
        raise ConfigurationError("Build the benchmark before freezing.")
    questions = [Question.model_validate(q) for q in read_json(root / "data/benchmark/questions.json")]
    expected = {c["ticker"]: c["split"] for c in config["companies"]}
    if len(questions) != len(expected)*5 or len({q.id for q in questions}) != len(questions):
        raise ConfigurationError("Benchmark questions are missing or duplicated.")
    for ticker, split in expected.items():
        cohort_questions = [q for q in questions if q.ticker == ticker]
        if len(cohort_questions) != 5 or any(q.split != split for q in cohort_questions):
            raise ConfigurationError("Company benchmark coverage/split is invalid.")
    environment = {"python": sys.version.split()[0], "packages": {name: version(name) for name in
                   ["openai", "httpx", "pandas", "pydantic", "python-dotenv", "beautifulsoup4"]}}
    environment_path = root / "data/benchmark/environment.json"
    if environment_path.exists() and read_json(environment_path) != environment:
        raise ConfigurationError("Installed environment differs from the recorded benchmark environment.")
    if not environment_path.exists():
        write_json(environment_path, environment)
    state = {"frozen_at": now(), "files": frozen_files(root)}
    if destination.exists():
        old = read_json(destination)
        if old["files"] != state["files"]:
            raise ConfigurationError("An existing freeze differs; create a new experiment instead of overwriting it.")
        return old
    write_json(destination, state)
    return state


def verify_freeze(root: Path) -> dict:
    config = experiment_config(root)
    path = root / "results" / config["experiment_id"] / "freeze.json"
    if not path.exists() and config["experiment_id"] == "pilot-2025-v1":
        path = root / "data/benchmark/freeze.json"
    if not path.exists():
        raise ConfigurationError("Freeze the benchmark and implementation before paid runs.")
    state = read_json(path)
    if state["files"] != frozen_files(root):
        raise ConfigurationError("Frozen inputs or implementation changed; paid execution refused.")
    environment = read_json(root / "data/benchmark/environment.json")
    if environment["python"] != sys.version.split()[0] or any(version(k) != v for k, v in environment["packages"].items()):
        raise ConfigurationError("Installed Python/dependencies differ from the frozen environment.")
    return state
