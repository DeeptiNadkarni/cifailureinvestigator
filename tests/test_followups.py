import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest

from ci_investigator.agent import Investigator, investigate
from ci_investigator.config import Settings
from ci_investigator.github import GitHub
from ci_investigator.model_budget import ModelBudget
from ci_investigator.schemas import InvestigationError, InvestigationRequest


def original_run(**updates):
    return {
        "id": 20, "workflow_id": 7, "head_branch": "main", "event": "push",
        "created_at": "2026-11-20T12:00:00Z", "status": "completed", "conclusion": "failure",
        "head_sha": "a" * 40, "path": ".github/workflows/tests.yml", **updates,
    }


def candidate_run(**updates):
    return original_run(**{"id": 19, "created_at": "2026-11-19T12:00:00Z", "conclusion": "success", "head_sha": "b" * 40, **updates})


def test_automatic_baseline_chooses_latest_earlier_success_and_filters_context():
    original = original_run()
    candidates = [
        candidate_run(), original_run(id=21, created_at="2026-11-21T12:00:00Z", conclusion="success"),
        original_run(id=18, created_at="2026-11-18T12:00:00Z", conclusion="success"),
        original_run(id=17, head_branch="other", conclusion="success"),
    ]
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"workflow_runs": candidates})

    github = GitHub("org", "repo", transport=httpx.MockTransport(handler))
    github.public = True
    try:
        assert github.comparison_run(original)["id"] == 19
        assert requests[0].url.params["branch"] == "main"
        assert requests[0].url.params["event"] == "push"
        assert requests[0].url.params["per_page"] == "30"
        assert requests[0].url.params["created"] == "<2026-11-20T12:00:00+00:00"
    finally:
        github.close()


@pytest.mark.parametrize("changes,later,code", [
    ({"workflow_id": 8}, False, "comparison_mismatch"),
    ({"head_branch": "other"}, False, "comparison_mismatch"),
    ({"event": "pull_request"}, False, "comparison_mismatch"),
    ({"status": "in_progress"}, False, "comparison_mismatch"),
    ({"created_at": "2026-11-21T12:00:00Z"}, False, "comparison_order"),
    ({"conclusion": "failure"}, False, "comparison_order"),
    ({}, True, "comparison_order"),
])
def test_comparison_rejects_mismatched_or_wrong_order_runs(changes, later, code):
    candidate = {**candidate_run(), **changes}
    github = GitHub("org", "repo", transport=httpx.MockTransport(lambda r: httpx.Response(200, json=candidate)))
    github.public = True
    try:
        with pytest.raises(InvestigationError) as caught:
            github.comparison_run(original_run(), "19", later=later)
        assert caught.value.code == code
    finally:
        github.close()


@pytest.fixture
def agent():
    github = Mock(owner="org", repo="repo")
    item = Investigator(github, "a" * 40, [{"id": 12, "name": "tests", "run_id": "20"}], ["python"])
    item.add("log:12", "log", "Failed tests", "ModuleNotFoundError: app")
    return item


def diagnosis(**updates):
    return {
        "status": "diagnosed", "summary": "Import failed [E1].",
        "findings": [{"title": "Missing package", "explanation": "The package was not installed.", "evidence_ids": ["E1"], "recommendation": "Inspect installation."}],
        **updates,
    }


def test_followup_objective_is_in_model_context_and_commit_is_not_mutable(agent):
    agent.task = {"action": "follow_up", "question": "Which install step is missing?"}
    messages = agent.model_messages(ModelBudget(Settings(_env_file=None)), 6000, [])
    payload = json.loads(messages[1]["content"])
    assert payload["task"]["question"] == "Which install step is missing?"
    assert payload["commit"] == "a" * 40
    assert "fresh retrieval" in messages[0]["content"]


def test_compared_files_are_cached_separately_and_pinned_to_each_commit(agent):
    agent.comparison = {"sha": "b" * 40}
    agent.github.file.side_effect = ["primary config", "baseline config"]
    first = agent.tool("inspect_file", '{"path":"pyproject.toml"}')["result"]
    second = agent.tool("inspect_file", '{"path":"pyproject.toml","scope":"comparison"}')["result"]
    repeated = agent.tool("inspect_file", '{"path":"pyproject.toml","scope":"comparison"}')["result"]
    assert first["id"] != second["id"] and second == repeated
    assert "baseline config" in second["content"] and "/blob/" + "b" * 40 in second["url"]
    assert [call.args for call in agent.github.file.call_args_list] == [
        ("pyproject.toml", "a" * 40), ("pyproject.toml", "b" * 40),
    ]
    assert agent.evidence_scopes[second["id"]] == "comparison"


def test_comparison_cannot_claim_a_diagnosis_without_both_run_scopes(agent):
    agent.comparison = {"sha": "b" * 40}
    with pytest.raises(InvestigationError, match="both runs"):
        agent.validate(json.dumps(diagnosis()))
    entry = agent.add("log:13", "log", "Baseline", "Tests passed.", scope="comparison")
    result = diagnosis(summary=f"Import failed [E1]; baseline passed [{entry.id}].")
    assert agent.validate(json.dumps(result)).status == "diagnosed"


def patch_diagnosis(file_id, **edit_updates):
    edit = {"path": "pyproject.toml", "before": "packages = []", "after": 'packages = ["app"]', "evidence_ids": [file_id], **edit_updates}
    return diagnosis(fix_draft={"edits": [edit], "caveats": ["Untested; review before applying."]})


def test_patch_draft_matches_exact_retrieved_source_and_never_writes_or_executes(agent):
    agent.task = {"action": "draft_fix"}
    agent.github.file.return_value = "[project]\npackages = []\n"
    entry = agent.tool("inspect_file", '{"path":"pyproject.toml"}')["result"]
    result = agent.validate(json.dumps(patch_diagnosis(entry["id"])))
    draft = agent.patch(result)
    assert draft["base_sha"] == "a" * 40
    assert '-packages = []\n+packages = ["app"]\n' in draft["diff"]
    assert draft["diff"].startswith("--- a/pyproject.toml\n+++ b/pyproject.toml\n")
    assert "Not executed" in draft["validation"]
    agent.github.file.assert_called_once_with("pyproject.toml", "a" * 40)


@pytest.mark.parametrize("source,updates", [
    ("packages = []\npackages = []", {}),
    ("packages = []", {"before": "invented text"}),
    ("packages = []", {"path": "not-inspected.toml"}),
    ("packages = []", {"evidence_ids": ["E1"]}),
    ("packages = []", {"after": "packages = []"}),
    ("packages = []\nsecret=[REDACTED]", {}),
])
def test_unverifiable_patch_edits_are_rejected(agent, source, updates):
    agent.task = {"action": "draft_fix"}
    agent.github.file.return_value = source
    entry = agent.tool("inspect_file", '{"path":"pyproject.toml"}')["result"]
    with pytest.raises(InvestigationError, match="No patch"):
        agent.validate(json.dumps(patch_diagnosis(entry["id"], **updates)))


def test_patch_without_final_newline_retains_valid_diff_marker(agent):
    agent.task = {"action": "draft_fix"}
    agent.github.file.return_value = "packages = []"
    entry = agent.tool("inspect_file", '{"path":"pyproject.toml"}')["result"]
    result = agent.validate(json.dumps(patch_diagnosis(entry["id"])))
    assert agent.patch(result)["diff"].count("\\ No newline at end of file") == 2


@pytest.mark.parametrize("action", ["compare_success", "check_later"])
def test_comparison_investigation_reads_both_logs_and_returns_separate_coverage(action):
    github = Mock(owner="org", repo="repo")
    github.run.return_value = original_run()
    github.failed_jobs.return_value = ([{"id": 12, "name": "tests", "conclusion": "failure"}], False)
    github.root_paths.return_value = ["pyproject.toml"]
    github.sanitize.side_effect = lambda text: text
    github.comparison_run.return_value = candidate_run()
    github.jobs.return_value = ([{"id": 13, "name": "tests", "conclusion": "success", "status": "completed"}], False)
    github.log.side_effect = ["pytest ModuleNotFoundError: app", "pytest tests passed"]
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        content=json.dumps(diagnosis(summary="Primary import failed [E1]; compared job passed [E2].")), tool_calls=[],
    ))])
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    request = InvestigationRequest(run_url="https://github.com/org/repo/actions/runs/20", action=action,
                                   comparison_run_url="https://github.com/org/repo/actions/runs/19")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client") as model:
        model.return_value.__enter__.return_value = client
        result = investigate(settings, "org", "repo", "20", request)
    assert [call.args[0] for call in github.log.call_args_list] == [12, 13]
    assert result["comparison"]["sha"] == "b" * 40
    assert result["coverage"]["reviewed_job_ids"] == [12]
    assert result["comparison"]["job"]["id"] == 13
    github.comparison_run.assert_called_once_with(original_run(), "19", later=action == "check_later")
