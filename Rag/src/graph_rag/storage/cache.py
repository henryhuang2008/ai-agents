"""Local, atomic cache for validated provider results."""

import json
from hashlib import sha256
from pathlib import Path
from uuid import uuid4


def fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_record(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ResultCache:
    def __init__(self, root: Path, kind: str):
        self.root = root / kind
        self.hits = 0
        self.misses = 0

    def get(self, key: str, validate):
        try:
            value = validate(json.loads((self.root / f"{key}.json").read_text(encoding="utf-8")))
        except (FileNotFoundError, ValueError, TypeError):
            self.misses += 1
            return None
        self.hits += 1
        return value

    def put(self, key: str, value: object) -> None:
        write_record(self.root / f"{key}.json", value)
