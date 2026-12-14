import re
from dataclasses import dataclass

MAX_CHUNK_CHARS = 1600


@dataclass(frozen=True)
class Section:
    heading: str
    content: str


def chunk_markdown(content: str) -> list[Section]:
    """Heading-aware text chunks; headings inside fenced examples stay literal."""
    sections: list[Section] = []
    headings: list[tuple[int, str]] = []
    lines: list[str] = []
    fence_char = ""
    fence_length = 0

    def flush() -> None:
        body = "\n".join(lines).strip()
        heading = " / ".join(title for _, title in headings) or "Overview"
        if len(heading) > 512:
            raise ValueError("Section heading path exceeds 512 characters")
        while body:
            cut = min(len(body), MAX_CHUNK_CHARS)
            if cut < len(body):
                boundary = body.rfind("\n", 0, cut)
                if boundary < cut // 2:
                    boundary = body.rfind(" ", 0, cut)
                if boundary > cut // 2:
                    cut = boundary
            sections.append(Section(heading, body[:cut].strip()))
            body = body[cut:].strip()
        lines.clear()

    for line in content.splitlines():
        fence = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if fence:
            marker = fence.group(1)
            if not fence_char:
                fence_char, fence_length = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_length:
                fence_char = ""
            lines.append(line)
            continue
        heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line) if not fence_char else None
        if heading:
            flush()
            level, title = len(heading.group(1)), heading.group(2)
            headings[:] = [(n, text) for n, text in headings if n < level]
            headings.append((level, title))
        else:
            lines.append(line)
    if fence_char:
        raise ValueError("Unclosed Markdown code fence")
    flush()
    if not sections or len(sections) > 128:
        raise ValueError("Runbook must contain between 1 and 128 non-empty chunks")
    return sections
