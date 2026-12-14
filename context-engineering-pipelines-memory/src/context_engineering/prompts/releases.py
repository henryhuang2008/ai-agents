"""Content-addressed local prompt releases. No hosted registry or GitHub required."""

from hashlib import sha256
import json
from pathlib import Path

from context_engineering.prompts.loader import load_prompt_bytes

NAMES = ("incident_agent", "conversation_summary", "memory_extractor", "incident_report")


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def immutable_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(raw)
    except FileExistsError:
        if path.read_bytes() != raw:
            raise ValueError("immutable release artifact already exists with different content")


class ReleaseRegistry:
    def __init__(self, manifest_dir, bundle_dir):
        self.manifest_dir, self.bundle_dir = Path(manifest_dir), Path(bundle_dir)

    def publish(self, prompt_dir):
        sources = {name: (Path(prompt_dir) / f"{name}.yaml").read_bytes().decode("utf-8") for name in NAMES}
        return self.publish_sources(sources)

    def publish_sources(self, sources):
        if set(sources) != set(NAMES):
            raise ValueError("a release requires all four baseline templates")
        prompts = {name: load_prompt_bytes(raw.encode()) for name, raw in sources.items()}
        if any(name != prompt.definition.name for name, prompt in prompts.items()):
            raise ValueError("prompt names must match the release entries")
        bundle = {"format_version": 1, "sources": sources,
                  "references": {name: prompt.reference.model_dump() for name, prompt in prompts.items()}}
        raw = canonical(bundle)
        digest = sha256(raw).hexdigest()
        release_id = "r_" + digest[:24]
        manifest = {"release_id": release_id, "content_hash": digest, "references": bundle["references"]}
        immutable_write(self.bundle_dir / f"{release_id}.json", raw)
        immutable_write(self.manifest_dir / f"{release_id}.json", canonical(manifest))
        return release_id

    def load(self, release_id):
        if not isinstance(release_id, str) or len(release_id) != 26 or not release_id.startswith("r_") or any(c not in "0123456789abcdef" for c in release_id[2:]):
            raise ValueError("invalid release identifier")
        manifest = json.loads((self.manifest_dir / f"{release_id}.json").read_bytes())
        raw = (self.bundle_dir / f"{release_id}.json").read_bytes()
        digest = sha256(raw).hexdigest()
        if manifest["release_id"] != release_id or manifest["content_hash"] != digest or release_id != "r_" + digest[:24]:
            raise ValueError("prompt release integrity check failed")
        bundle = json.loads(raw)
        if bundle.get("format_version") != 1 or set(bundle["sources"]) != set(NAMES):
            raise ValueError("unsupported or incomplete prompt release")
        prompts = {name: load_prompt_bytes(source.encode()) for name, source in bundle["sources"].items()}
        references = {name: prompt.reference.model_dump() for name, prompt in prompts.items()}
        if references != bundle["references"] or references != manifest["references"]:
            raise ValueError("release template references changed")
        return prompts
