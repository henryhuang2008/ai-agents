"""Build, version, publish, and filter immutable catalog contents."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import yaml

FORMAT_VERSION = 1


def fingerprint(value):
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_yaml(path):
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or type(value.get("version")) is not int:
        raise ValueError(f"{path.name} must be a YAML mapping with an integer version.")
    return value


def name_list(value, location):
    if (not isinstance(value, list) or not value
            or not all(isinstance(x, str) and x for x in value)
            or len(set(value)) != len(value)):
        raise ValueError(f"{location} must be a nonempty list of distinct names.")
    return value


def read_settings(policy_path, business_path):
    policy = read_yaml(policy_path)
    name_list(policy.get("schemas"), "policy.schemas")
    for object_id, columns in policy["exposure"].items():
        name_list(columns, f"exposure.{object_id}")
    for name, profile in policy["profiles"].items():
        if not isinstance(profile.get("database_role"), str) or not profile["database_role"]:
            raise ValueError(f"Profile {name} requires a database_role.")
        for object_id in name_list(profile.get("objects"), f"profile.{name}.objects"):
            if object_id not in policy["exposure"]:
                raise ValueError(f"Profile {name} references unconfigured exposure {object_id}.")
    return policy, read_yaml(business_path)


def merge_business(objects, business, diagnostics):
    definitions = business.get("objects", {})
    for object_id in sorted(definitions.keys() - objects.keys()):
        diagnostics.append({"kind": "missing_business_object", "object": object_id})
    for object_id, obj in objects.items():
        authored = definitions.get(object_id, {})
        present = {column["name"] for column in obj["columns"]}
        known_columns = {}
        metrics = {}
        incomplete = not authored
        for name, definition in authored.get("columns", {}).items():
            if name in present:
                known_columns[name] = definition
            else:
                incomplete = True
                diagnostics.append({"kind": "missing_business_column", "object": object_id, "name": name})
        for name, metric in authored.get("metrics", {}).items():
            required = set(name_list(metric.get("columns"), f"metric.{object_id}.{name}.columns"))
            if required <= present:
                metrics[name] = {key: metric[key] for key in ("formula", "description", "columns")}
            else:
                incomplete = True
                diagnostics.append({
                    "kind": "unresolved_metric", "object": object_id, "name": name,
                    "missing_columns": sorted(required - present),
                })
        obj["business"] = {
            "description": authored.get("description"),
            "grain": authored.get("grain"),
            "synonyms": authored.get("synonyms", []),
            "columns": known_columns,
            "metrics": metrics,
            "status": "incomplete" if incomplete else "ready",
        }


def merge_relationships(objects, detected, curated, diagnostics):
    graph = list(detected)
    curated_ids = set()
    for relationship in curated:
        name = relationship["id"]
        if name in curated_ids:
            raise ValueError(f"Duplicate curated relationship {name}.")
        curated_ids.add(name)
        ends = []
        for side in ("from", "to"):
            object_id = relationship[f"{side}_object"]
            columns = name_list(relationship[f"{side}_columns"], f"relationship.{name}.{side}_columns")
            ends.append(set(columns) <= {c["name"] for c in objects.get(object_id, {}).get("columns", [])})
        if not all(ends) or len(relationship["from_columns"]) != len(relationship["to_columns"]):
            diagnostics.append({"kind": "unresolved_relationship", "name": name})
            continue
        entry = {key: relationship[key] for key in (
            "id", "from_object", "to_object", "from_columns", "to_columns", "cardinality", "guidance"
        )}
        graph.append({**entry, "id": f"curated:{name}", "source": "curated"})
    return sorted(graph, key=lambda edge: edge["id"])


def catalog_content(inspection, policy, business):
    diagnostics = []
    objects = {
        name: {**obj, "fingerprint": fingerprint(obj)}
        for name, obj in inspection["objects"].items()
    }
    merge_business(objects, business, diagnostics)
    relationships = merge_relationships(
        objects, inspection["relationships"], business.get("relationships", []), diagnostics
    )
    eligibility = {}
    for profile, rule in policy["profiles"].items():
        role = rule["database_role"]
        effective = inspection["readable_columns"].get(role, {})
        visible = {}
        for object_id in rule["objects"]:
            allowed = policy["exposure"][object_id]
            present = {c["name"] for c in objects.get(object_id, {}).get("columns", [])}
            if not set(allowed) <= present:
                diagnostics.append({
                    "kind": "unresolved_exposure", "object": object_id, "profile": profile,
                    "missing_columns": sorted(set(allowed) - present),
                })
            elif set(allowed) <= set(effective.get(object_id, [])):
                visible[object_id] = allowed
        eligibility[profile] = visible

    return {
        "format_version": FORMAT_VERSION,
        "policy_version": policy["version"],
        "business_version": business["version"],
        "settings_fingerprint": fingerprint({"policy": policy, "business": business}),
        "objects": objects,
        "relationships": relationships,
        "eligible": eligibility,
        "diagnostics": diagnostics,
    }


def compare(before, after):
    old = before.get("objects", {})
    new = after["objects"]
    removed = old.keys() - new.keys()
    added = new.keys() - old.keys()
    old_oid = {old[name]["oid"]: name for name in removed}
    return {
        "added": sorted(added),
        "removed": sorted(removed),
        "changed": sorted(
            name for name in old.keys() & new.keys()
            if old[name]["fingerprint"] != new[name]["fingerprint"]
        ),
        "possible_renames": [
            {"from": old_oid[new[name]["oid"]], "to": name}
            for name in sorted(added) if new[name]["oid"] in old_oid
        ],
        "eligibility_changed": sorted(
            name for name in before.get("eligible", {}).keys() | after["eligible"].keys()
            if before.get("eligible", {}).get(name) != after["eligible"].get(name)
        ),
        "business_or_policy_changed": (
            before.get("settings_fingerprint") != after["settings_fingerprint"]
        ),
    }


def read_snapshot(directory):
    path = directory / "current.json"
    if not path.exists():
        raise FileNotFoundError(f"No catalog at {path}. Run refresh first.")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    if (snapshot["content"]["format_version"] != FORMAT_VERSION
            or fingerprint(snapshot["content"]) != snapshot["version"]):
        raise ValueError(f"Unsupported or inconsistent catalog snapshot at {path}.")
    return snapshot


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def publish(directory, content, *, prepare=None):
    """Publish under the refresh lock. Only current.json is the active pointer."""
    try:
        previous = read_snapshot(directory)
    except FileNotFoundError:
        previous = {}
    version = fingerprint(content)
    now = datetime.now(timezone.utc).isoformat()
    unchanged = previous.get("version") == version
    snapshot = {
        "version": version,
        "checked_at": now,
        "published_at": previous["published_at"] if unchanged else now,
        "previous_version": previous.get("previous_version") if unchanged else previous.get("version"),
        "changes": compare(previous.get("content", {}), content),
        "content": content,
    }
    if prepare is not None:
        snapshot["indexes"] = prepare(snapshot)
    elif unchanged and "indexes" in previous:
        snapshot["indexes"] = previous["indexes"]
    history = directory / "versions" / f"{version}.json"
    if not history.exists():
        write_json(history, snapshot)
    write_json(directory / "current.json", snapshot)
    return snapshot


def project_object(obj, allowed):
    business = obj["business"]
    return {
        "id": obj["id"],
        "kind": obj["kind"],
        "columns": [
            {key: column[key] for key in ("name", "type", "nullable")}
            for column in obj["columns"] if column["name"] in allowed
        ],
        "keys": [key for key in obj["keys"] if set(key["columns"]) <= allowed and key["validated"]],
        "business": {
            **business,
            "columns": {name: text for name, text in business["columns"].items() if name in allowed},
            "metrics": {
                name: metric for name, metric in business["metrics"].items()
                if set(metric["columns"]) <= allowed
            },
        },
    }


def authorized_context(snapshot, live, profile):
    saved = snapshot["content"]
    if profile not in live["eligible"]:
        raise ValueError(f"Unknown catalog profile {profile}.")
    if saved["settings_fingerprint"] != live["settings_fingerprint"]:
        raise ValueError("Catalog settings changed. Refresh before serving context.")
    objects = {}
    columns = {}
    for name, approved in saved["eligible"].get(profile, {}).items():
        if (approved == live["eligible"][profile].get(name)
                and saved["objects"][name]["fingerprint"] == live["objects"][name]["fingerprint"]):
            columns[name] = set(approved)
            objects[name] = project_object(saved["objects"][name], columns[name])
    live_edges = {edge["id"]: edge for edge in live["relationships"]}
    graph = [
        edge for edge in saved["relationships"]
        if edge == live_edges.get(edge["id"])
        and set(edge["from_columns"]) <= columns.get(edge["from_object"], set())
        and set(edge["to_columns"]) <= columns.get(edge["to_object"], set())
    ]
    output = {"profile": profile, "catalog_version": snapshot["version"], "objects": objects,
              "relationships": graph}
    return {**output, "context_fingerprint": fingerprint(output)}
