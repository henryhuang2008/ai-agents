"""Bounded public HTTP retrieval and simple visible HTML extraction."""

import hashlib
import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from plan_and_execute.agent.runtime.budget import RunBudget


class SourceError(RuntimeError):
    """Structured tool failure, safe to show to the model and in a report."""


@dataclass
class Document:
    url: str
    title: str
    text: str
    publisher: str = "Unknown"
    published_at: str | None = None
    retrieved_at: str = ""


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self.hidden = 0
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden += 1
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)
            if self.in_title:
                self.title_parts.append(data)


def public_addresses(host: str) -> list[str]:
    return list(
        {str(answer[4][0]) for answer in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    )


def validate_public_url(url: str, resolver: Callable[[str], list[str]] = public_addresses):
    try:
        parsed = urlsplit(url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.port not in {None, 80, 443}
        ):
            raise SourceError(
                "Only public HTTP(S) URLs without credentials or custom ports are supported"
            )
        addresses = resolver(parsed.hostname)
        if not addresses or any(
            not ipaddress.ip_address(address).is_global for address in addresses
        ):
            raise SourceError("Non-public source destination blocked")
    except (OSError, ValueError):
        raise SourceError("Source destination could not be validated") from None


def read_response(
    client: httpx.Client, url: str, budget: RunBudget, *, headers=None, max_bytes=1_000_000
) -> tuple[bytes, httpx.Response]:
    with client.stream(
        "GET", url, headers=headers, follow_redirects=False, timeout=min(20, budget.remaining())
    ) as response:
        budget.check()
        stream = response.extensions.get("network_stream")
        if stream:
            peer = stream.get_extra_info("server_addr")
            if peer and not ipaddress.ip_address(peer[0]).is_global:
                raise SourceError("Non-public connection blocked")
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_bytes():
            budget.check()
            size += len(chunk)
            if size > max_bytes:
                raise SourceError("Source response exceeds size limit")
            chunks.append(chunk)
        return b"".join(chunks), response


class WebFetcher:
    mode = "web"

    def __init__(
        self,
        client: httpx.Client | None = None,
        resolver: Callable[[str], list[str]] = public_addresses,
    ):
        self.client = client if client is not None else httpx.Client(trust_env=False)
        self.resolver = resolver

    def fetch(self, url: str, budget: RunBudget) -> Document:
        current = url
        try:
            for _ in range(4):
                validate_public_url(current, self.resolver)
                body, response = read_response(self.client, current, budget)
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise SourceError("Redirect has no destination")
                    current = urljoin(current, location)
                    continue
                if response.status_code != 200:
                    raise SourceError(f"Source unavailable (HTTP {response.status_code})")
                kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if kind not in {"text/html", "text/plain", "application/xhtml+xml"}:
                    raise SourceError("Unsupported source content type")
                text = body.decode(response.encoding or "utf-8", errors="replace")
                title = urlsplit(current).hostname or current
                if kind != "text/plain":
                    parser = VisibleHTML()
                    parser.feed(text)
                    text = " ".join(parser.parts)
                    title = " ".join(parser.title_parts) or title
                text = " ".join(text.split())[:24000]
                if not text:
                    raise SourceError("Source has no extractable text")
                return Document(current, title, text, retrieved_at=datetime.now(UTC).isoformat())
            raise SourceError("Source redirect limit reached")
        except httpx.HTTPError:
            raise SourceError("Source request failed or timed out") from None

    def close(self):
        self.client.close()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
