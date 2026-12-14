"""Extract only the public diagnosis from an unfinished JSON report, never reasoning fields."""

import json
import re


def diagnosis_prefix(buffer: str) -> str:
    match = re.search(r'"diagnosis"\s*:\s*"', buffer)
    if not match:
        return ""
    start = position = match.end()
    while position < len(buffer):
        char = buffer[position]
        if char == '"':
            break
        if char == "\\":
            if position + 1 >= len(buffer):
                break
            width = 6 if buffer[position + 1] == "u" else 2
            if position + width > len(buffer):
                break
            position += width
        else:
            position += 1
    try:
        value = json.loads('"' + buffer[start:position] + '"')
        # A fragmented JSON unicode escape can contain only the high surrogate so far.
        return value[:2000].encode("utf-8", "ignore").decode() if isinstance(value, str) else ""
    except ValueError:
        return ""
