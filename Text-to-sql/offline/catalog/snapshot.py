"""Combine PostgreSQL structure, business definitions, and exposure policy."""

import hashlib
import json
from pathlib import Path

import yaml


FORMAT_VERSION = 1


def fingerprint(value) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def read_yaml(path: Path) -> dict:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or type(value.get("version")) is not int:
        raise ValueError(f"{path.name} must be a YAML mapping with an integer version.")
    return value


def name_list(value, location: str) -> list[str]:
    if (not isinstance(value, list) or not value
            or not all(isinstance(item, str) and item for item in value)
            or len(set(value)) != len(value)):
        raise ValueError(f"{location} must be a nonempty list of distinct names.")
    return value


def read_settings(policy_path: Path, business_path: Path) -> tuple[dict, dict]:
    policy = read_yaml(policy_path)
    business = read_yaml(business_path)
    name_list(policy.get("schemas"), "policy.schemas")
    for object_id, columns in policy["exposure"].items():
        name_list(columns, f"exposure.{object_id}")
    for name, profile in policy["profiles"].items():
        if not isinstance(profile.get("database_role"), str) or not profile["database_role"]:
            raise ValueError(f"Profile {name} requires a database_role.")
        for object_id in name_list(profile.get("objects"), f"profile.{name}.objects"):
            if object_id not in policy["exposure"]:
                raise ValueError(f"Profile {name} references unconfigured exposure {object_id}.")
    for profile, guidance in business.get("profile_guidance", {}).items():
        if profile not in policy["profiles"]:
            raise ValueError(f"Business guidance references unknown profile {profile}.")
        name_list(guidance, f"profile_guidance.{profile}")
    return policy, business


def merge_business(objects: dict, business: dict, diagnostics: list) -> None:
    definitions = business.get("objects", {})
    for object_id in sorted(definitions.keys() - objects.keys()):
        diagnostics.append({"kind": "missing_business_object", "object": object_id})

    for object_id, obj in objects.items():
        authored = definitions.get(object_id, {})
        present = {column["name"] for column in obj["columns"]}
        known_columns = {}
        metrics = {}
        incomplete = not (authored.get("description") and authored.get("grain"))
        if incomplete:
            diagnostics.append({"kind": "incomplete_business_definition", "object": object_id})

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


def merge_relationships(objects: dict, detected: list, curated: list, diagnostics: list) -> list:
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


def catalog_content(inspection: dict, policy: dict, business: dict) -> dict:
    present_schemas = {schema["name"] for schema in inspection["schemas"]}
    diagnostics = [{"kind": "missing_schema", "schema": name}
                   for name in policy["schemas"] if name not in present_schemas]
    objects = {
        name: {**obj, "fingerprint": fingerprint(obj)}
        for name, obj in inspection["objects"].items()
    }
    merge_business(objects, business, diagnostics)
    relationships = merge_relationships(
        objects, inspection["relationships"], business.get("relationships", []), diagnostics,
    )

    eligibility = {}
    profile_roles = {}
    for profile, rule in policy["profiles"].items():
        role = rule["database_role"]
        profile_roles[profile] = role
        effective = inspection["readable_columns"].get(role, {})
        visible = {}
        for object_id in rule["objects"]:
            allowed = policy["exposure"][object_id]
            present = {c["name"] for c in objects.get(object_id, {}).get("columns", [])}
            missing = set(allowed) - present
            denied = set(allowed) - set(effective.get(object_id, []))
            if missing:
                diagnostics.append({
                    "kind": "unresolved_exposure", "object": object_id, "profile": profile,
                    "missing_columns": sorted(missing),
                })
            elif denied:
                diagnostics.append({
                    "kind": "unavailable_privileges", "object": object_id, "profile": profile,
                    "denied_columns": sorted(denied),
                })
            else:
                visible[object_id] = allowed
        eligibility[profile] = visible

    return {
        "format_version": FORMAT_VERSION,
        "database": inspection["database"],
        "server_version": inspection["server_version"],
        "schemas": inspection["schemas"],
        "policy_version": policy["version"],
        "business_version": business["version"],
        "settings_fingerprint": fingerprint({"policy": policy, "business": business}),
        "objects": objects,
        "relationships": relationships,
        "readable_columns": inspection["readable_columns"],
        "profile_roles": profile_roles,
        "eligible": eligibility,
        "profile_guidance": business.get("profile_guidance", {}),
        "source_notes": business.get("source_notes", []),
        "diagnostics": diagnostics,
    }


def compare(before: dict, after: dict) -> dict:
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
        "access_changed": before.get("readable_columns", {}) != after["readable_columns"],
        "business_or_policy_changed": before.get("settings_fingerprint") != after["settings_fingerprint"],
    }


def project_object(obj: dict, allowed: set[str]) -> dict:
    business = obj["business"]
    return {
        "id": obj["id"],
        "schema_name": obj["schema_name"],
        "name": obj["name"],
        "kind": obj["kind"],
        "source_fingerprint": obj["fingerprint"],
        "columns": [
            {key: column[key] for key in ("name", "position", "type", "nullable")}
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


def project_catalog(content: dict, version: str) -> dict:
    """Create the profile-scoped handoff without private source metadata."""
    profiles = {}
    for profile, eligible in sorted(content["eligible"].items()):
        columns = {name: set(allowed) for name, allowed in eligible.items()}
        objects = {name: project_object(content["objects"][name], allowed) for name, allowed in columns.items()}
        relationships = [
            edge for edge in content["relationships"]
            if set(edge["from_columns"]) <= columns.get(edge["from_object"], set())
            and set(edge["to_columns"]) <= columns.get(edge["to_object"], set())
        ]
        context = {
            "profile": profile,
            "catalog_version": version,
            "database_role": content["profile_roles"][profile],
            "objects": objects,
            "relationships": relationships,
            "guidance": content["profile_guidance"].get(profile, []),
        }
        profiles[profile] = {**context, "context_fingerprint": fingerprint(context)}

    return {"artifact_format_version": FORMAT_VERSION, "catalog_version": version, "profiles": profiles}
