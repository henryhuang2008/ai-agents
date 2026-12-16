from pathlib import Path
from typing import Iterator

import yaml
from pydantic import ValidationError

from .models import ActiveVersions, PromptVersion, SUPPORTED_FIELDS, StrictPositiveInt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROMPTS_DIR = PROJECT_ROOT / "prompts"


class PromptStoreError(ValueError):
    pass


class _UniqueKeyLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    mapping: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise PromptStoreError(f"duplicate YAML mapping key: {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _validate_field(field: str) -> str:
    if field not in SUPPORTED_FIELDS:
        raise PromptStoreError(f"unsupported prompt field: {field}")
    return field


def _validate_version(version: int) -> int:
    if isinstance(version, bool) or not isinstance(version, int) or version <= 0:
        raise PromptStoreError("version must be a strict positive integer")
    return version


def _read_yaml(path: Path) -> object:
    if not path.is_file():
        raise PromptStoreError(f"missing prompt file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
        return yaml.load(text, Loader=_UniqueKeyLoader)
    except PromptStoreError:
        raise
    except yaml.YAMLError as exc:
        raise PromptStoreError(f"malformed YAML at {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise PromptStoreError(f"prompt file is not valid UTF-8: {path}") from exc


def load_prompt(field: str, version: int, prompts_dir: Path | None = None) -> PromptVersion:
    field = _validate_field(field)
    version = _validate_version(version)
    base = (prompts_dir or DEFAULT_PROMPTS_DIR).resolve()
    path = base / field / f"v{version:03d}.yaml"
    data = _read_yaml(path)
    try:
        prompt = PromptVersion.model_validate(data)
    except ValidationError as exc:
        raise PromptStoreError(f"invalid prompt record at {path}: {exc}") from exc
    if prompt.field != field:
        raise PromptStoreError(f"field mismatch at {path}: requested {field}, record has {prompt.field}")
    if prompt.version != version:
        raise PromptStoreError(f"version mismatch at {path}: requested {version}, record has {prompt.version}")
    return prompt


def list_versions(field: str, prompts_dir: Path | None = None) -> list[int]:
    field = _validate_field(field)
    directory = ((prompts_dir or DEFAULT_PROMPTS_DIR).resolve() / field)
    if not directory.is_dir():
        return []
    versions = []
    for path in directory.iterdir():
        if path.is_file() and path.name.startswith("v") and path.suffix == ".yaml":
            stem = path.stem
            if len(stem) > 1 and stem[1:].isdigit():
                versions.append(int(stem[1:]))
    return sorted(set(versions))


def load_active_versions(prompts_dir: Path | None = None) -> ActiveVersions:
    base = (prompts_dir or DEFAULT_PROMPTS_DIR).resolve()
    path = base / "active.yaml"
    data = _read_yaml(path)
    try:
        return ActiveVersions.model_validate(data)
    except ValidationError as exc:
        raise PromptStoreError(f"invalid active manifest at {path}: {exc}") from exc


def load_active_prompt(field: str, prompts_dir: Path | None = None) -> PromptVersion:
    field = _validate_field(field)
    active = load_active_versions(prompts_dir)
    return load_prompt(field, active.fields[field], prompts_dir)


def load_active_prompts(prompts_dir: Path | None = None) -> dict[str, PromptVersion]:
    active = load_active_versions(prompts_dir)
    base = prompts_dir
    return {field: load_prompt(field, active.fields[field], base) for field in SUPPORTED_FIELDS}
