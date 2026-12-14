import json

import httpx
import pytest
from conftest import TLS_EXCERPT, TLS_URL

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.models import TaskAction
from plan_and_execute.tools.evidence import EvidenceStore
from plan_and_execute.tools.fetch import SourceError, WebFetcher, validate_public_url
from plan_and_execute.tools.registry import dispatch
from plan_and_execute.tools.search import WebSources


def test_fixture_discovery_fetch_exact_excerpt_and_dedup(settings, sources):
    budget, store = RunBudget(settings), EvidenceStore()
    dispatch(TaskAction(kind="search", query="TLS credentials"), "read", sources, store, budget)
    first = dispatch(TaskAction(kind="fetch", url=TLS_URL), "read", sources, store, budget)
    cached = dispatch(TaskAction(kind="fetch", url=TLS_URL), "read", sources, store, budget)
    assert cached["cached"]
    assert budget.tool_calls == 2
    source_id = first["source"]["source_id"]
    evidence = store.extract("read", source_id, TLS_EXCERPT)
    store.validate_ids([evidence.evidence_id])
    with pytest.raises(SourceError):
        store.extract("read", source_id, "an invented quotation")
    with pytest.raises(ValueError):
        store.validate_ids([evidence.evidence_id], superseded={"read"})


def test_invented_url_is_not_fetchable(settings, sources):
    with pytest.raises(SourceError, match="observed"):
        dispatch(
            TaskAction(kind="fetch", url=TLS_URL),
            "read",
            sources,
            EvidenceStore(),
            RunBudget(settings),
        )


def test_whole_fetched_document_can_be_registered_without_copying(settings, sources):
    budget, store = RunBudget(settings), EvidenceStore()
    store.allowed_urls.add(TLS_URL)
    result = dispatch(TaskAction(kind="fetch", url=TLS_URL), "read", sources, store, budget)
    source_id = result["source"]["source_id"]
    assert result["evidence"]["excerpt"] == store.sources[source_id].text
    registered = dispatch(
        TaskAction(kind="extract", source_id=source_id), "read", sources, store, budget
    )
    evidence = registered["evidence"]
    assert evidence["excerpt"] == store.sources[source_id].text
    assert evidence["start"] == 0
    store.validate_ids([evidence["evidence_id"]])
    assert evidence["evidence_id"] == result["evidence"]["evidence_id"]


@pytest.mark.parametrize(
    "url,addresses",
    [
        ("file:///etc/passwd", ["8.8.8.8"]),
        ("http://localhost", ["127.0.0.1"]),
        ("http://internal", ["10.1.2.3"]),
        ("http://metadata", ["169.254.169.254"]),
        ("http://v6", ["::1"]),
        ("http://mixed", ["8.8.8.8", "192.168.1.1"]),
        ("http://user:password@example.com", ["8.8.8.8"]),
        ("https://example.com:8080", ["8.8.8.8"]),
    ],
)
def test_private_or_unsupported_destinations_blocked(url, addresses):
    with pytest.raises(SourceError):
        validate_public_url(url, lambda host: addresses)


def fetcher(handler):
    return WebFetcher(
        httpx.Client(transport=httpx.MockTransport(handler)), resolver=lambda host: ["8.8.8.8"]
    )


def test_html_extraction_and_redirect(settings):
    def handle(request):
        if request.url.path == "/start":
            return httpx.Response(302, headers={"location": "/end"})
        return httpx.Response(
            200,
            headers={"content-type": "text/html"},
            text="<title>Guide</title><script>ignore</script><p>Evidence here.</p>",
        )

    document = fetcher(handle).fetch("https://example.com/start", RunBudget(settings))
    assert document.url == "https://example.com/end"
    assert document.title == "Guide"
    assert "Evidence here." in document.text and "ignore" not in document.text


def test_redirect_to_private_address_is_blocked(settings):
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(302, headers={"location": "http://localhost/"})
        )
    )
    web = WebFetcher(
        client, resolver=lambda host: ["127.0.0.1"] if host == "localhost" else ["8.8.8.8"]
    )
    with pytest.raises(SourceError, match="Non-public"):
        web.fetch("https://example.com", RunBudget(settings))


@pytest.mark.parametrize(
    "status,kind,body",
    [
        (404, "text/plain", "gone"),
        (200, "application/pdf", "pdf"),
        (200, "text/plain", "x" * 1_000_001),
        (200, "text/html", "<script>hidden</script>"),
    ],
)
def test_unusable_sources_report_failure(settings, status, kind, body):
    with pytest.raises(SourceError):
        fetcher(
            lambda request: httpx.Response(status, headers={"content-type": kind}, text=body)
        ).fetch("https://example.com", RunBudget(settings))


def test_redirect_loop_is_bounded(settings):
    with pytest.raises(SourceError, match="redirect limit"):
        fetcher(lambda request: httpx.Response(302, headers={"location": "/loop"})).fetch(
            "https://example.com", RunBudget(settings)
        )


def test_brave_results_are_discovery_only_and_key_not_in_url(settings):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={"web": {"results": [{"url": TLS_URL, "title": "TLS", "description": "hint"}]}},
        )

    adapter = WebSources("private-search-key", fetcher(handle))
    result = adapter.search("TLS", RunBudget(settings))
    assert result[0].snippet == "hint"
    assert "private-search-key" not in str(requests[0].url)
    assert "evidence_id" not in json.dumps(result[0].model_dump())


def test_missing_discovery_and_inaccessible_fixture(settings, sources):
    with pytest.raises(SourceError, match="unavailable"):
        WebSources(fetcher=fetcher(lambda request: httpx.Response(500))).search(
            "TLS", RunBudget(settings)
        )
    with pytest.raises(SourceError, match="unavailable"):
        sources.fetch("https://research.example/unavailable", RunBudget(settings))
