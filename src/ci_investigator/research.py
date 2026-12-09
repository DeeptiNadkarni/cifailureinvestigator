import ipaddress
import re
import time
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .github import redact
from .schemas import InvestigationError


class SearchResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    url: str
    raw_content: str | None = None
    published_date: str | None = None


class SearchResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    results: list[SearchResult] = Field(max_length=5)


def public_source_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (
            parsed.scheme != "https" or parsed.username or parsed.password
            or parsed.port not in (None, 443) or parsed.fragment
            or "." not in host or host.endswith((".local", ".internal", ".localhost"))
            or len(url) > 2000 or redact(url) != url
        ):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return bool(re.fullmatch(r"[a-zA-Z0-9.-]+", host))
    except ValueError:
        return False


class WebResearch:
    def __init__(self, key: str, transport=None):
        self.key = key
        self.attempted = False
        self.client = httpx.Client(
            timeout=httpx.Timeout(20, connect=5), follow_redirects=False,
            trust_env=False, transport=transport,
        )

    def close(self):
        self.client.close()

    def search(self, query: str) -> list[SearchResult]:
        if not self.key:
            raise InvestigationError("research_unconfigured", "Web research is unavailable: a server-side Tavily key has not been configured.", 503)
        if (
            not 3 <= len(query) <= 200 or not re.fullmatch(r"[A-Za-z0-9 ._:+/@()'-]+", query)
            or redact(query) != query or self.key in query
            or re.search(r"https?://|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", query)
        ):
            raise InvestigationError("research_query", "Use a short public error signature and package/version keywords, not URLs, code, credentials or full logs.")
        if self.attempted:
            raise InvestigationError("research_limit", "The one-web-search allowance has been used. Inspect cached research or conclude from run evidence.")
        self.attempted = True
        try:
            deadline = time.monotonic() + 30
            with self.client.stream(
                "POST", "https://api.tavily.com/search",
                headers={"Authorization": f"Bearer {self.key}"},
                json={
                    "query": query, "search_depth": "basic", "auto_parameters": False,
                    "max_results": 3, "include_answer": False,
                    "include_raw_content": "text", "include_published_date": True,
                    "include_domains": [
                        "github.com", "docs.python.org", "docs.pytest.org",
                        "docs.npmjs.com", "www.typescriptlang.org",
                        "learn.microsoft.com", "maven.apache.org",
                    ],
                    "include_domains_mode": "prefer",
                },
            ) as response:
                if response.status_code != 200:
                    raise InvestigationError(
                        "research_unavailable",
                        f"Web search failed (HTTP {response.status_code}); check the dedicated key, free-tier quota or provider availability. No retry was made.",
                        502,
                    )
                data = bytearray()
                for chunk in response.iter_bytes(chunk_size=16_384):
                    data.extend(chunk)
                    if len(data) > 512_000 or time.monotonic() > deadline:
                        raise InvestigationError("research_limit", "Web search response exceeded its download or time limit; no retry was made.")
            parsed = SearchResponse.model_validate_json(bytes(data))
        except httpx.HTTPError as exc:
            raise InvestigationError("research_unavailable", "Web search could not complete; no retry was made.", 502) from exc
        except ValidationError as exc:
            raise InvestigationError("research_response", "Web search returned an invalid response; no retry was made.", 502) from exc
        results = []
        seen = set()
        for result in parsed.results:
            if not public_source_url(result.url) or self.key in result.url or result.url in seen:
                continue
            # A search snippet is not a substitute for a retrieved source passage.
            if not result.raw_content or not result.raw_content.strip():
                continue
            seen.add(result.url)
            result.raw_content = redact(result.raw_content.replace(self.key, "[REDACTED]"))[:48_000]
            result.title = redact(result.title.replace(self.key, "[REDACTED]"))[:250]
            results.append(result)
        if not results:
            raise InvestigationError("research_no_sources", "Search returned no supported source text. Search snippets alone were not admitted as evidence.")
        return results
