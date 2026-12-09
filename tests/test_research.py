import json

import httpx
import pytest

from ci_investigator.research import WebResearch
from ci_investigator.schemas import InvestigationError


def test_basic_search_reads_source_text_and_never_retries():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"results": [
            {"title": "pytest imports", "url": "https://docs.pytest.org/en/stable/goodpractices.html",
             "raw_content": "ModuleNotFoundError: compare installation and interpreter.", "published_date": "2026-01-01"},
            {"title": "Only a snippet", "url": "https://example.com/snippet", "content": "Do not cite this."},
            {"title": "Internal", "url": "https://127.0.0.1/secrets", "raw_content": "private"},
        ]})

    research = WebResearch("dedicated-test-key", httpx.MockTransport(respond))
    try:
        matches = research.search("pytest ModuleNotFoundError 8.3")
        assert len(matches) == 1
        assert matches[0].raw_content.startswith("ModuleNotFoundError")
        body = json.loads(requests[0].content)
        assert body["search_depth"] == "basic" and body["auto_parameters"] is False
        assert body["include_raw_content"] == "text" and body["include_answer"] is False
        assert requests[0].headers["Authorization"] == "Bearer dedicated-test-key"
        with pytest.raises(InvestigationError, match="one-web-search"):
            research.search("pytest another error")
        assert len(requests) == 1
    finally:
        research.close()


@pytest.mark.parametrize("query", [
    "token=secret", "Bearer abcdefgh", "tvly-secret-123",
    "pytest\nfull log", "https://example.com", "user@example.com",
    "x" * 201, "print('private');", "dedicated-test-key",
])
def test_unsafe_queries_never_leave_the_server(query):
    def unexpected(request):
        pytest.fail("Invalid queries must not reach the provider")

    research = WebResearch("dedicated-test-key", httpx.MockTransport(unexpected))
    try:
        with pytest.raises(InvestigationError) as exc:
            research.search(query)
        assert exc.value.code == "research_query"
        assert research.attempted is False
    finally:
        research.close()


@pytest.mark.parametrize("status", [401, 429, 432, 500])
def test_provider_failures_are_explicit_and_consume_search_allowance(status):
    research = WebResearch("test-key", httpx.MockTransport(
        lambda request: httpx.Response(status, text="sensitive provider error")
    ))
    try:
        with pytest.raises(InvestigationError) as exc:
            research.search("pytest imports")
        assert str(status) in exc.value.message
        assert "sensitive" not in exc.value.message
        with pytest.raises(InvestigationError) as second:
            research.search("pytest imports")
        assert second.value.code == "research_limit"
    finally:
        research.close()


@pytest.mark.parametrize(("response", "expected"), [
    (httpx.Response(200, json={"results": [{"title": "snippet", "url": "https://example.com", "content": "not source text"}]}), "research_no_sources"),
    (httpx.Response(200, text="not json"), "research_response"),
    (httpx.Response(200, content=b"x" * 512_001), "research_limit"),
    (httpx.Response(302, headers={"location": "https://example.com"}), "research_unavailable"),
])
def test_snippets_malformed_oversized_and_redirected_responses_are_not_evidence(response, expected):
    research = WebResearch("test-key", httpx.MockTransport(lambda request: response))
    try:
        with pytest.raises(InvestigationError) as exc:
            research.search("pytest imports")
        assert exc.value.code == expected
    finally:
        research.close()
