"""Frozen-corpus and Brave discovery adapters sharing the same source interface."""

import json
import re
from importlib.resources import files
from typing import Protocol

import httpx

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.models import SourceCandidate
from plan_and_execute.tools.fetch import Document, SourceError, WebFetcher, read_response


class SourceAdapter(Protocol):
    mode: str

    def search(self, query: str, budget: RunBudget) -> list[SourceCandidate]: ...
    def fetch(self, url: str, budget: RunBudget) -> Document: ...
    def description(self) -> dict: ...
    def close(self): ...


class FixtureSources:
    mode = "fixture"

    def __init__(self):
        self.corpus = json.loads(
            files("plan_and_execute.data")
            .joinpath("research/corpus.json")
            .read_text(encoding="utf-8")
        )

    def description(self):
        return {
            "mode": self.mode,
            "as_of": self.corpus["as_of"],
            "notice": "Synthetic frozen research corpus; not current web research.",
            "search_available": True,
            "catalog": [
                {
                    key: item.get(key)
                    for key in ("url", "title", "publisher", "published_at", "unavailable")
                }
                for item in self.corpus["documents"]
            ],
        }

    def search(self, query: str, budget: RunBudget) -> list[SourceCandidate]:
        terms = set(re.findall(r"[a-z0-9]+", query.lower())) - {
            "the",
            "and",
            "for",
            "with",
            "a",
            "of",
            "to",
        }
        ranked = []
        for item in self.corpus["documents"]:
            score = len(
                terms & set(re.findall(r"[a-z0-9]+", (item["title"] + " " + item["text"]).lower()))
            )
            if score:
                ranked.append((score, item))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return [
            SourceCandidate(url=item["url"], title=item["title"], snippet=item["text"][:160])
            for _, item in ranked[:5]
        ]

    def fetch(self, url: str, budget: RunBudget) -> Document:
        budget.check()
        for item in self.corpus["documents"]:
            if item["url"] == url:
                if item.get("unavailable"):
                    raise SourceError("Frozen source is deliberately unavailable")
                return Document(
                    url,
                    item["title"],
                    item["text"],
                    item["publisher"],
                    item.get("published_at"),
                    self.corpus["as_of"],
                )
        raise SourceError("Source is not present in the frozen corpus")

    def close(self):
        pass


class WebSources:
    mode = "web"

    def __init__(self, search_key: str | None = None, fetcher: WebFetcher | None = None):
        self.search_key = search_key
        self.fetcher = fetcher if fetcher is not None else WebFetcher()

    def description(self):
        return {
            "mode": self.mode,
            "search_available": bool(self.search_key),
            "notice": "Public web retrieval. Brave key for discovery; seed URLs work directly.",
        }

    def search(self, query: str, budget: RunBudget) -> list[SourceCandidate]:
        if not self.search_key:
            raise SourceError(
                "Live discovery is unavailable; provide seed URLs or configure Brave Search"
            )
        url = str(
            httpx.URL(
                "https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": 5}
            )
        )
        try:
            body, response = read_response(
                self.fetcher.client,
                url,
                budget,
                headers={"X-Subscription-Token": self.search_key, "Accept": "application/json"},
            )
            if response.status_code != 200:
                raise SourceError(f"Discovery unavailable (HTTP {response.status_code})")
            items = json.loads(body).get("web", {}).get("results", [])
            return [
                SourceCandidate(
                    url=item["url"], title=item["title"], snippet=item.get("description", "")[:500]
                )
                for item in items[:5]
            ]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise SourceError("Discovery request failed or returned invalid results") from None

    def fetch(self, url: str, budget: RunBudget) -> Document:
        return self.fetcher.fetch(url, budget)

    def close(self):
        self.fetcher.close()
