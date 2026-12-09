import pytest
from fastapi.testclient import TestClient

from ci_investigator import main
from ci_investigator.config import Settings
from ci_investigator.limits import DemoLimits
from ci_investigator.schemas import InvestigationError


@pytest.fixture(autouse=True)
def isolate_allowance(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(
        _env_file=None, demo_sqlite_path=str(tmp_path / "limits.sqlite3"),
        demo_daily_limit=30,
        azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test",
    ))


def test_health_and_configuration_readiness(monkeypatch):
    monkeypatch.setattr(main, "settings", Settings(_env_file=None, azure_openai_endpoint="", azure_openai_deployment=""))
    with TestClient(main.app) as client:
        live = client.get("/healthz", follow_redirects=False)
        assert live.status_code == 200 and live.json() == {"status": "ok"}
        assert client.get("/readyz").status_code == 503
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unconfigured"
        assert "request_id" in response.json()["error"]


def test_rejects_large_and_unexpected_request_bodies():
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", content=b"x" * 2049, headers={"Content-Type": "application/json"})
        assert response.status_code == 413
        assert client.post("/api/investigate", json={"run_url": "bad", "token": "never-echo-me"}).status_code == 422
        assert "never-echo-me" not in client.post("/api/investigate", json={"token": "never-echo-me"}).text


def test_redaction_preserves_response_structure(monkeypatch):
    monkeypatch.setattr(main, "investigate", lambda *args: {"status": "insufficient_evidence", "content": "token=abc123", "nested": ["raw-server-token"]})
    monkeypatch.setattr(main, "settings", main.settings.model_copy(update={"github_token": Settings(_env_file=None, github_token="raw-server-token").github_token}))
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1"})
        assert response.status_code == 200
        assert response.json()["content"] == "token=[REDACTED]"
        assert response.json()["nested"] == ["[REDACTED]"]


def test_configured_research_key_is_removed_from_api_output(monkeypatch):
    monkeypatch.setattr(main, "settings", main.settings.model_copy(update={
        "tavily_api_key": Settings(_env_file=None, tavily_api_key="dedicated-search-secret").tavily_api_key,
    }))
    monkeypatch.setattr(main, "investigate", lambda *args: {
        "status": "insufficient_evidence", "content": "dedicated-search-secret",
    })
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1"})
        assert response.json()["content"] == "[REDACTED]"


def test_anonymous_request_consumes_allowance_even_if_investigation_fails(monkeypatch):
    def fail(*args):
        raise InvestigationError("github_error", "Logs unavailable.", 502)
    monkeypatch.setattr(main, "investigate", fail)
    with TestClient(main.app) as client:
        assert client.get("/api/allowance").json()["remaining"] == 30
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1"})
        assert response.status_code == 502
        status = client.get("/api/allowance").json()
        assert status["used"] == 1 and not status["busy"]


def test_api_rejects_exhausted_allowance_without_calling_the_agent(monkeypatch):
    def seed(state):
        from datetime import datetime, timezone
        state.day = datetime.now(timezone.utc).date().isoformat()
        state.used = 30
    with DemoLimits(main.settings) as limits:
        limits.backend.mutate(seed)
    def unexpected(*args):
        pytest.fail("The agent must not run after the daily limit")
    monkeypatch.setattr(main, "investigate", unexpected)
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1"})
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "daily_limit"


@pytest.mark.parametrize("fields", [
    {"action": "follow_up"},
    {"action": "check_later"},
    {"action": "post_issue"},
    {"action": "follow_up", "question": "x" * 601},
    {"action": "draft_fix", "comparison_run_url": "https://github.com/org/repo/actions/runs/2"},
    {"action": "compare_success", "comparison_run_url": "https://github.com/other/repo/actions/runs/2"},
])
def test_invalid_followups_are_rejected_before_spending_a_slot(fields):
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", json={"run_url": "https://github.com/org/repo/actions/runs/1", **fields})
        assert response.status_code == 422
        assert client.get("/api/allowance").json()["used"] == 0


def test_followup_is_a_separately_metered_action_and_receives_only_validated_inputs(monkeypatch):
    received = []
    def followup(*args):
        received.append(args[-1])
        return {"status": "insufficient_evidence"}
    monkeypatch.setattr(main, "investigate", followup)
    with TestClient(main.app) as client:
        response = client.post("/api/investigate", json={
            "run_url": "https://github.com/org/repo/actions/runs/1", "action": "follow_up",
            "question": "Which installation step is missing?",
        })
        assert response.status_code == 200
        assert received[0].action == "follow_up"
        assert received[0].question == "Which installation step is missing?"
        status = client.get("/api/allowance").json()
        assert status["used"] == 1 and not status["busy"]
