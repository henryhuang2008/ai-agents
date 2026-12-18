"""Prepare deterministic, profile-scoped text documents for embedding."""

from llama_index.core.schema import TextNode


PREPROCESSING_VERSION = 1


def object_text(obj: dict, relationships: list, guidance: list) -> str:
    business = obj["business"]
    lines = [
        f"Object: {obj['id']}",
        f"Description: {business['description'] or ''}",
        f"Grain: {business['grain'] or ''}",
        "Business terms: " + ", ".join(business["synonyms"]),
    ]
    for column in obj["columns"]:
        name = column["name"]
        lines.append(f"Column {name}: {column['type']}. {business['columns'].get(name, '')}")
    for name, metric in sorted(business["metrics"].items()):
        lines.append(f"Metric {name}: {metric['description']} Formula: {metric['formula']}")
    for edge in sorted(relationships, key=lambda item: item["id"]):
        if obj["id"] in (edge["from_object"], edge["to_object"]):
            lines.append(
                f"Relationship: {edge['from_object']} ({', '.join(edge['from_columns'])}) to "
                f"{edge['to_object']} ({', '.join(edge['to_columns'])}); {edge['cardinality']}. "
                f"{edge.get('guidance', '')}"
            )
    lines.extend(f"Profile guidance: {rule}" for rule in guidance)
    return "\n".join(lines)


def byte_chunks(value: str, limit: int):
    """Split text on line boundaries when possible, preserving Unicode."""
    if limit < 4:
        raise ValueError("The UTF-8 byte limit must be at least four bytes.")
    block = ""
    for line in value.splitlines(keepends=True):
        if len((block + line).encode("utf-8")) <= limit:
            block += line
            continue
        if block.strip():
            yield block.strip()
        block = ""
        size = 0
        for char in line:
            width = len(char.encode("utf-8"))
            if size + width > limit:
                if block.strip():
                    yield block.strip()
                block, size = "", 0
            block += char
            size += width
    if block.strip():
        yield block.strip()


def profile_documents(context: dict, limit: int) -> list[TextNode]:
    nodes = []
    for name, obj in sorted(context["objects"].items()):
        text = object_text(obj, context["relationships"], context["guidance"])
        for position, chunk in enumerate(byte_chunks(text, limit)):
            nodes.append(TextNode(
                id_=f"{name}#{position}", text=chunk,
                metadata={"object_id": name, "profile": context["profile"], "chunk": position},
                excluded_embed_metadata_keys=["object_id", "profile", "chunk"],
            ))
    return nodes
