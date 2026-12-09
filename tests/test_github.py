import base64

import httpx
import pytest

from ci_investigator.github import GitHub, MAX_LOG_BYTES, parse_run_url, redact, trusted_log_url
from ci_investigator.schemas import InvestigationError


@pytest.mark.parametrize("url", [
    "https://github.com.evil.example/org/repo/actions/runs/12",
    "http://github.com/org/repo/actions/runs/12",
    "https://github.com@evil.example/org/repo/actions/runs/12",
    "https://github.com/org/../actions/runs/12",
    "https://github.com/org/repo/actions/runs/0",
    "https://github.com/org/repo/actions/runs/12?url=https://evil.example",
    "https://github.com/org/repo/actions/runs/12/attempts/2",
    "https://github.com/org/repo/actions/runs/12#step:1",
])
def test_rejects_noncanonical_run_urls(url):
    with pytest.raises(InvestigationError, match="URL|attempts"):
        parse_run_url(url)


def test_parses_public_run_url():
    assert parse_run_url(" https://github.com/my-org/my.repo/actions/runs/123/ ") == ("my-org", "my.repo", "123")


@pytest.mark.parametrize("url", [
    "http://productionresultssa0.blob.core.windows.net/log",
    "https://arbitrarytenant.blob.core.windows.net/log",
    "https://productionresultssa0.blob.core.windows.net.evil.example/log",
    "https://productionresultssa0.blob.core.windows.net:8080/log",
    "https://evil@productionresultssa0.blob.core.windows.net/log",
    "https://127.0.0.1/log", "/relative",
])
def test_rejects_untrusted_log_hosts(url):
    assert not trusted_log_url(url)


def test_public_repository_guard_runs_before_content_read():
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"private": True, "visibility": "private"})
    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    try:
        with pytest.raises(InvestigationError, match="confirmed public"):
            github.file("package.json", "a" * 40)
        assert requests == []
        with pytest.raises(InvestigationError, match="Only public"):
            github.ensure_public()
        assert len(requests) == 1
    finally:
        github.close()


@pytest.mark.parametrize("status", [401, 403, 503])
def test_github_errors_report_status_without_provider_details(status):
    github = GitHub("org", "repo", "server-token", httpx.MockTransport(
        lambda req: httpx.Response(status, json={"message": "server-token private-provider-detail"})
    ))
    try:
        with pytest.raises(InvestigationError) as caught:
            github.ensure_public()
        assert caught.value.code == "github_error"
        assert f"HTTP {status}" in caught.value.message
        assert "server-token" not in caught.value.message
        assert "private-provider-detail" not in caught.value.message
        if status == 401:
            assert "credential" in caught.value.message
    finally:
        github.close()


@pytest.mark.parametrize(("status", "code", "detail"), [
    (410, "logs_gone", "expired or been deleted"),
    (401, "logs_authentication", "rejected authentication"),
    (403, "logs_forbidden", "Permissions, rate limits or access policies"),
    (404, "logs_not_found", "does not establish expiration"),
    (503, "logs_unavailable", "temporary GitHub problem"),
])
def test_unavailable_log_reports_specific_reason_without_provider_details(status, code, detail):
    github = GitHub("org", "repo", transport=httpx.MockTransport(
        lambda req: httpx.Response(status, text="https://example.com/log?sig=private")
    ))
    github.public = True
    try:
        with pytest.raises(InvestigationError) as caught:
            github.log(12)
        assert caught.value.code == code
        assert f"HTTP {status}" in caught.value.message
        assert detail in caught.value.message
        assert "sig=" not in caught.value.message
    finally:
        github.close()


def test_log_redirect_drops_auth_and_never_follows_second_redirect():
    requests = []
    def handler(request):
        requests.append(request)
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"location": "https://productionresultssa0.blob.core.windows.net/log?sig=secret"})
        return httpx.Response(302, headers={"location": "https://evil.example/log"})
    github = GitHub("org", "repo", "server-token", httpx.MockTransport(handler))
    github.public = True
    try:
        with pytest.raises(InvestigationError):
            github.log(12)
        assert len(requests) == 2
        assert requests[0].headers["authorization"] == "Bearer server-token"
        assert "authorization" not in requests[1].headers
    finally:
        github.close()


def test_unsafe_redirect_is_never_requested():
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(302, headers={"location": "https://attacker.example/log"})
    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    github.public = True
    try:
        with pytest.raises(InvestigationError, match="unsupported log download host"):
            github.log(1)
        assert len(requests) == 1
    finally:
        github.close()


def test_trusted_download_redacts_exact_token_and_does_not_expose_signed_url():
    def handler(request):
        if request.url.host == "api.github.com":
            return httpx.Response(302, headers={"location": "https://productionresultssa0.blob.core.windows.net/log?sig=private-signature"})
        assert "authorization" not in request.headers
        return httpx.Response(200, text="failed: raw-server-token")
    github = GitHub("org", "repo", "raw-server-token", httpx.MockTransport(handler))
    github.public = True
    try:
        assert github.log(12) == "failed: [REDACTED]"
    finally:
        github.close()


def test_large_log_is_rejected():
    github = GitHub("org", "repo", transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b"x" * (MAX_LOG_BYTES + 1))))
    github.public = True
    try:
        with pytest.raises(InvestigationError, match="512 KB"):
            github.log(1)
    finally:
        github.close()


def test_file_read_uses_fixed_commit_and_rejects_traversal():
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"type": "file", "encoding": "base64", "size": 2, "content": base64.b64encode(b"{}").decode()})
    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    github.public = True
    try:
        assert github.file("package.json", "a" * 40) == "{}"
        assert requests[0].url.params["ref"] == "a" * 40
        for path in ["../secret", "/etc/passwd", "a//b", "a/%2e%2e/b", "https://evil.example"]:
            with pytest.raises(InvestigationError):
                github.file(path, "a" * 40)
        assert len(requests) == 1
    finally:
        github.close()


def test_recovery_reads_only_the_job_linked_check_and_bounds_annotations():
    requests = []
    def handler(request):
        requests.append(request)
        if request.url.path.endswith("/annotations"):
            assert request.url.params["per_page"] == "20"
            return httpx.Response(200, json=[{
                "path": "x.py", "start_line": 1, "message": "failure " * 500, "annotation_level": "failure",
            }] * 21)
        return httpx.Response(200, json={
            "id": 12, "head_sha": "a" * 40, "check_suite": {"id": 7}, "conclusion": "failure",
            "output": {"annotations_count": 25, "summary": "summary", "annotations_url": "https://evil.example/ignored"},
        })
    github = GitHub("org", "repo", "server-token", httpx.MockTransport(handler))
    github.public = True
    try:
        report = github.check_report({"check_run_url": "https://api.github.com/repos/org/repo/check-runs/12"}, "a" * 40, 7)
        assert len(requests) == 2
        assert all(request.url.host == "api.github.com" for request in requests)
        assert len(report["annotations"]) == 20 and report["annotations_may_be_incomplete"]
        assert len(report["annotations"][0]["message"]) <= 1000
        assert "evil.example" not in str(report)
    finally:
        github.close()


@pytest.mark.parametrize("check_url", [
    "https://evil.example/check-runs/12",
    "https://api.github.com/repos/other/repo/check-runs/12",
    "https://api.github.com/repos/org/repo/check-runs/12?redirect=evil",
])
def test_recovery_rejects_unscoped_check_urls_without_requests(check_url):
    transport = httpx.MockTransport(lambda req: pytest.fail("Must not request an unscoped check"))
    github = GitHub("org", "repo", transport=transport)
    github.public = True
    try:
        with pytest.raises(InvestigationError, match="exact check-run"):
            github.check_report({"check_run_url": check_url}, "a" * 40, 7)
    finally:
        github.close()


@pytest.mark.parametrize("sha,suite", [("b" * 40, 7), ("a" * 40, 8)])
def test_recovery_discards_check_output_for_another_commit_or_workflow_suite(sha, suite):
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={
            "id": 12, "head_sha": sha, "check_suite": {"id": suite}, "output": {"annotations_count": 1},
        })
    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    github.public = True
    try:
        with pytest.raises(InvestigationError, match="did not match"):
            github.check_report({"check_run_url": "https://api.github.com/repos/org/repo/check-runs/12"}, "a" * 40, 7)
        assert len(requests) == 1
    finally:
        github.close()


def test_commit_recovery_is_pinned_paginated_and_limits_patch_context():
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={
            "sha": "a" * 40, "commit": {"message": "Change code"},
            "files": [{"filename": f"file-{i}.py", "patch": "x" * 5000} for i in range(25)],
        })
    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    github.public = True
    try:
        changes = github.commit_changes("a" * 40)
        assert requests[0].url.path.endswith("/commits/" + "a" * 40)
        assert requests[0].url.params["per_page"] == "20"
        assert len(changes["files"]) == 20 and changes["files_may_be_incomplete"]
        assert len(changes["files"][0]["patch_excerpt"]) == 1500
        assert changes["files"][3]["patch_excerpt"] == ""
        with pytest.raises(InvestigationError, match="fixed SHA"):
            github.commit_changes("main")
        assert len(requests) == 1
    finally:
        github.close()


def test_redacts_credentials_and_terminal_escape_sequences():
    result = redact('token=abc123\nAuthorization: Bearer abc.xyz\n\x1b[31mfailed\x1b[0m ghp_123456\n{"access_token": "do-not-return"}')
    assert "abc123" not in result and "abc.xyz" not in result and "ghp_123456" not in result
    assert "do-not-return" not in result
    assert "\x1b" not in result and "failed" in result
