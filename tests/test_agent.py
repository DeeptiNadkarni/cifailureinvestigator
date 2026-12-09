import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import httpx

from ci_investigator.agent import Investigator, MAX_TOOL_CALLS, TOOLS, investigate
from ci_investigator.schemas import InvestigationError, InvestigationRequest
from ci_investigator.config import Settings
from ci_investigator.model_budget import ModelBudget
from ci_investigator.research import SearchResult


def make_agent():
    github = Mock(owner="org", repo="repo")
    agent = Investigator(github, "a" * 40, [{"id": 12, "name": "tests", "run_id": "1"}], ["python"])
    agent.add("log:12", "log", "test log", "ModuleNotFoundError: app")
    agent.primary_job_id = 12
    return agent


def recovery_github():
    github = Mock(owner="org", repo="repo")
    github.run.return_value = {
        "head_sha": "a" * 40, "name": "pre-commit", "path": ".github/workflows/checks.yml",
        "check_suite_id": 7, "event": "pull_request",
    }
    github.failed_jobs.return_value = ([
        {"id": 12, "name": "Windows", "conclusion": "failure"},
        {"id": 13, "name": "Linux", "conclusion": "failure"},
    ], False)
    github.sanitize.side_effect = lambda value: value
    github.log.side_effect = [
        InvestigationError("logs_gone", "GitHub no longer provides these logs. (GitHub HTTP 410.)"),
        InvestigationError("logs_forbidden", "GitHub refused access. (GitHub HTTP 403.)"),
    ]
    github.root_paths.return_value = [".pre-commit-config.yaml", "pyproject.toml"]
    github.file.side_effect = lambda path, sha: {
        ".github/workflows/checks.yml": "jobs:\n  main:\n    steps:\n      - run: uv run pre-commit run --all-files\n",
        ".pre-commit-config.yaml": "repos:\n  - repo: https://github.com/astral-sh/ruff-pre-commit\n    hooks:\n      - id: ruff-check\n",
        "pyproject.toml": "[project]\nrequires-python = '>=3.10'\n",
    }[path]
    github.check_report.return_value = {"annotations": [{"message": "Process completed with exit code 1."}]}
    github.commit_changes.return_value = {"files": [{"filename": "src/completion.py", "status": "modified"}]}
    return github


def test_unreadable_logs_recover_pinned_context_and_report_zero_log_coverage():
    github = recovery_github()
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        tool_calls=[], content=output(["E1", "E3"], status="partial", summary="Pre-commit is configured [E3]; the failing hook remains unknown [E1]."),
    ))])
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client") as model:
        model.return_value.__enter__.return_value = client
        result = investigate(settings, "org", "repo", "1")
    assert result["status"] == "partial"
    assert result["recovery"]["analysis"] == "model"
    next_steps = result["recovery"]["next_steps"]
    assert next_steps[0]["command"] == "uv run pre-commit run --all-files"
    assert next_steps[0]["evidence_ids"] == ["E3"]
    assert "ruff-check" in next_steps[1]["detail"]
    assert "src/completion.py" in next_steps[2]["detail"]
    assert "not proof it ran or failed" in next_steps[0]["detail"]
    assert [(issue["code"], issue["job_name"], issue["url"]) for issue in result["log_issues"]] == [
        ("logs_gone", "Windows", "https://github.com/org/repo/actions/runs/1/job/12"),
        ("logs_forbidden", "Linux", "https://github.com/org/repo/actions/runs/1/job/13"),
    ]
    assert result["coverage"]["reviewed_job_ids"] == []
    assert result["coverage"]["primary_job_id"] == 12
    assert ".pre-commit-config.yaml" in result["coverage"]["files"]
    assert all(call.args[1] == "a" * 40 for call in github.file.call_args_list)
    snapshot = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    context = "\n".join(entry["content"] for entry in snapshot["evidence"])
    assert "ruff-check" in context and "src/completion.py" in context and "exit code 1" in context
    assert snapshot["evidence_recovery"] is True
    assert snapshot["task"]["recovered_next_checks"] == next_steps
    github.check_report.assert_called_once_with(github.failed_jobs.return_value[0][0], "a" * 40, 7)
    github.close.assert_called_once()


@pytest.mark.parametrize("unavailable_sources", [False, True])
def test_recovery_keeps_cited_facts_and_visible_errors_when_sources_or_model_fail(unavailable_sources):
    github = recovery_github()
    if unavailable_sources:
        github.check_report.side_effect = InvestigationError("check_unavailable", "Check output was deleted.")
        github.commit_changes.side_effect = httpx.ReadTimeout("private connection detail")
        github.file.side_effect = InvestigationError("github_error", "File unavailable.")
        github.root_paths.side_effect = InvestigationError("github_error", "Tree unavailable.")
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client"), \
         patch.object(Investigator, "diagnose", side_effect=InvestigationError("model_budget", "Model budget exhausted.")):
        result = investigate(settings, "org", "repo", "1")
    assert result["status"] == "partial"
    assert result["diagnosis"]["findings"]
    assert "[E1]" in result["diagnosis"]["summary"]
    assert result["recovery"]["analysis"] == "facts_only"
    assert result["recovery"]["next_steps"]
    assert "model_budget" in result["recovery"]["limitation"]
    assert result["coverage"]["reviewed_job_ids"] == []
    assert any(step["tool"] == "recovery_synthesis" and step["status"] == "limited" for step in result["steps"])
    if unavailable_sources:
        assert all("command" not in step for step in result["recovery"]["next_steps"])
        assert len(result["evidence"]) == 1
        assert any("recover_commit_changes" in notice for notice in result["notices"])
        assert "private connection detail" not in json.dumps(result)
    else:
        assert result["recovery"]["next_steps"][0]["command"] == "uv run pre-commit run --all-files"


@pytest.mark.parametrize("run_value", ["|", ">-", "'pytest'", "${{ inputs.command }}", "x" * 1001])
def test_recovery_does_not_offer_incomplete_or_yaml_encoded_commands(run_value):
    github = recovery_github()
    github.file.side_effect = lambda path, sha: (
        f"jobs:\n  main:\n    steps:\n      - run: {run_value}\n        pytest\n"
        if path.endswith("checks.yml") else "No inline workflow command."
    )
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client"), \
         patch.object(Investigator, "diagnose", side_effect=InvestigationError("model_budget", "Model budget exhausted.")):
        result = investigate(settings, "org", "repo", "1")
    assert "No single-line run command was extracted" in result["recovery"]["next_steps"][0]["detail"]
    assert all("command" not in step for step in result["recovery"]["next_steps"])


@pytest.mark.parametrize("empty", ["", " \n"])
def test_empty_logs_use_recovery_instead_of_counting_excerpt_headers_as_runtime_evidence(empty):
    github = recovery_github()
    github.log.side_effect = None
    github.log.return_value = empty
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client"), \
         patch.object(Investigator, "diagnose", side_effect=InvestigationError("model_budget", "No model allowance.")):
        result = investigate(settings, "org", "repo", "1")
    assert result["status"] == "partial"
    assert result["coverage"]["reviewed_job_ids"] == []
    assert all(entry["kind"] != "log" for entry in result["evidence"])
    assert all(issue["code"] == "logs_empty" for issue in result["log_issues"])


def test_recovery_rejects_promoted_causes_invented_citations_and_patch_drafts():
    agent = make_agent()
    agent.recovery_mode = True
    with pytest.raises(InvestigationError, match="partial findings"):
        agent.validate(output())
    with pytest.raises(InvestigationError, match="not retrieved"):
        agent.validate(output(["E999"], status="partial"))
    raw = json.loads(output(status="partial"))
    raw["fix_draft"] = {"edits": [{"path": "x.py", "before": "a", "after": "b", "evidence_ids": ["E1"]}], "caveats": ["Untested"]}
    with pytest.raises(InvestigationError, match="patch"):
        agent.validate(json.dumps(raw))
    metadata = agent.add("metadata", "metadata", "Steps", '{"conclusion":"failure"}')
    assert agent.validate(output([metadata.id], status="partial", summary=f"Failure recorded [{metadata.id}].")).status == "partial"


def test_recovery_accepts_honest_abstention_but_still_checks_citations_and_patches():
    agent = make_agent()
    agent.recovery_mode = True
    raw = {"status": "insufficient_evidence", "summary": "Runtime logs are unavailable.",
           "findings": [], "unknowns": ["The failing command and runtime cause cannot be established."]}
    assert agent.validate(json.dumps(raw)).status == "insufficient_evidence"
    raw["summary"] += " [E999]"
    with pytest.raises(InvestigationError, match="not retrieved"):
        agent.validate(json.dumps(raw))
    raw["summary"] = "Runtime logs are unavailable."
    raw["fix_draft"] = {"edits": [{"path": "x.py", "before": "a", "after": "b", "evidence_ids": ["E1"]}],
                        "caveats": ["Untested"]}
    with pytest.raises(InvestigationError, match="patch"):
        agent.validate(json.dumps(raw))


def test_recovery_comparison_still_matches_context_and_keeps_both_scopes_without_logs():
    github = recovery_github()
    github.comparison_run.return_value = {
        "id": 2, "head_sha": "b" * 40, "conclusion": "success", "head_branch": "main", "event": "pull_request",
    }
    github.jobs.return_value = ([{"id": 14, "name": "Windows", "status": "completed", "conclusion": "success"}], False)
    github.log.side_effect = InvestigationError("logs_gone", "Logs gone.")
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    request = InvestigationRequest(run_url="https://github.com/org/repo/actions/runs/1", action="compare_success")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client"), \
         patch.object(Investigator, "diagnose", side_effect=InvestigationError("model_budget", "No model allowance.")):
        result = investigate(settings, "org", "repo", "1", request)
    assert result["status"] == "partial" and result["comparison"]["sha"] == "b" * 40
    assert any(f["title"] == "Matched comparison outcome" for f in result["diagnosis"]["findings"])
    assert any(issue["job_id"] == 14 for issue in result["log_issues"])
    assert result["coverage"]["reviewed_job_ids"] == []

def output(ids=None, status="diagnosed", summary="Import failed [E1]"):
    return json.dumps({"status": status, "summary": summary, "findings": [
        {"title": "Import failed", "explanation": "The collection log reports a missing module.",
         "evidence_ids": ids or ["E1"], "recommendation": "Inspect the package installation step."}
    ]})


def test_validates_known_evidence_and_rejects_invented_references():
    agent = make_agent()
    assert agent.validate(output()).status == "diagnosed"
    for raw in [output(["E999"]), output(summary="Import failed [E999]"), output(summary="No citation")]:
        with pytest.raises(InvestigationError, match="evidence|references"):
            agent.validate(raw)


def test_bracketed_log_and_configuration_text_are_not_evidence_citations():
    agent = make_agent()
    raw = json.loads(output(summary="The [ERROR] log mentions [project] configuration [E1]."))
    raw["findings"][0].update(
        title="Failure in [build-system]",
        explanation="The log contains [WARNING] and [python] markers.",
        recommendation="Check [tool.pytest.ini_options] and [options].",
    )
    assert agent.validate(json.dumps(raw)).status == "diagnosed"


@pytest.mark.parametrize("field", ["summary", "title", "explanation", "recommendation", "evidence_ids"])
def test_unknown_evidence_references_remain_rejected_in_every_output_field(field):
    agent = make_agent()
    raw = json.loads(output())
    if field == "summary":
        raw[field] += " [E999]"
    elif field == "evidence_ids":
        raw["findings"][0][field] = ["E1", "not-retrieved"]
    else:
        raw["findings"][0][field] += " [E999]"
    with pytest.raises(InvestigationError, match="not retrieved"):
        agent.validate(json.dumps(raw))


@pytest.mark.parametrize("ref", ["E0", "E01"])
def test_nonexistent_numeric_citation_ids_are_not_ignored(ref):
    with pytest.raises(InvestigationError, match="not retrieved"):
        make_agent().validate(output(summary=f"Import failed [E1] [{ref}]"))


def test_external_guidance_alone_does_not_establish_a_diagnosis():
    agent = make_agent()
    agent.add("web:1", "web", "imports", "Import issues need source inspection.")
    with pytest.raises(InvestigationError, match="general knowledge"):
        agent.validate(output(["E2"]))


def test_explicit_insufficient_evidence_is_allowed_without_findings():
    agent = make_agent()
    diagnosis = agent.validate('{"status":"insufficient_evidence","summary":"Need the test source to identify the cause.","findings":[]}')
    assert diagnosis.findings == []


def test_web_research_and_cached_follow_up_are_grounded_and_bounded():
    agent = make_agent()
    agent.research = Mock()
    text = "\n".join(f"routine documentation line {n}" for n in range(3000))
    text += "\nModuleNotFoundError: install the package in the selected interpreter."
    agent.research.search.return_value = [SearchResult(
        title="pytest imports", url="https://docs.pytest.org/imports",
        raw_content=text, published_date="2026-01-01",
    )]
    first = agent.tool("search_web", '{"query":"pytest ModuleNotFoundError"}')
    entry = first["result"]["matches"][0]
    assert entry["kind"] == "web" and "ModuleNotFoundError" in entry["content"]
    assert entry["retrieved_at"] and entry["published_date"] == "2026-01-01"
    follow_up = agent.tool("read_web_source", json.dumps({"evidence_id": entry["id"], "start_line": 100, "line_count": 3}))
    assert "routine documentation line 99" in follow_up["result"]["content"]
    assert follow_up["result"]["retrieved_at"] == entry["retrieved_at"]
    agent.research.search.assert_called_once()
    assert agent.validate(output(["E1", entry["id"]])).status == "diagnosed"
    with pytest.raises(InvestigationError, match="general knowledge"):
        agent.validate(output([entry["id"]]))
    assert agent.tool("read_web_source", '{"evidence_id":"E999"}')["error"] == "invalid_source"


def test_missing_search_configuration_is_an_explicit_tool_error_and_notice():
    agent = make_agent()
    result = agent.tool("search_web", '{"query":"pytest imports"}')
    assert result["error"] == "research_unconfigured"
    assert agent.research_notices and agent.steps[-1]["status"] == "limited"
    assert agent.validate(output()).status == "diagnosed"


def test_tools_are_allowlisted_job_scoped_and_bounded():
    agent = make_agent()
    assert agent.tool("execute_shell", '{"command":"echo nope"}')["error"] == "tool_not_allowed"
    assert agent.tool("read_job_log", '{"job_id":999}')["error"] == "invalid_job"
    assert agent.tool("inspect_file", '{"path":"x","url":"https://evil.example"}')["error"] == "tool_not_allowed"
    agent.calls = MAX_TOOL_CALLS
    assert agent.tool("search_web", '{"query":"pytest"}')["error"] == "tool_limit"
    assert agent.calls == MAX_TOOL_CALLS
    agent.github.log.assert_not_called()
    agent.github.file.assert_not_called()


def test_file_inspection_is_cached_and_pinned():
    agent = make_agent()
    agent.github.file.return_value = "[project]"
    first = agent.tool("inspect_file", '{"path":"pyproject.toml"}')
    second = agent.tool("inspect_file", '{"path":"pyproject.toml"}')
    assert first == second
    agent.github.file.assert_called_once_with("pyproject.toml", "a" * 40)


def test_model_cannot_overflow_parallel_tool_call_budget():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Inspect the missing context."}
    call = SimpleNamespace(id="call", function=SimpleNamespace(name="read_job_log", arguments='{"job_id":12}'))
    message = SimpleNamespace(tool_calls=[call] * (MAX_TOOL_CALLS + 1))
    client = Mock()
    client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=message)]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=output(), tool_calls=[]))]),
    ]
    assert agent.diagnose(client, "deployment").status == "diagnosed"
    assert agent.calls == MAX_TOOL_CALLS
    assert agent.steps[-1]["tool"] == "tool_budget"
    assert "tools" not in client.chat.completions.create.call_args.kwargs
    agent.github.log.assert_not_called()


def test_repeated_large_log_reads_leave_space_for_files_and_research():
    agent = make_agent()
    agent.github.log.return_value = "\n".join(f"progress {n}" for n in range(6000))
    agent.cache.clear()
    for start in (1, 500, 1000, 1500):
        agent.tool("read_job_log", json.dumps({"job_id": 12, "start_line": start, "line_count": 120}))
    assert sum(len(e.content) for e in agent.source_entries["log:12"]) <= 12_000
    agent.github.file.return_value = "[project]\nrequires-python = '>=3.10'"
    assert "result" in agent.tool("inspect_file", '{"path":"pyproject.toml"}')
    agent.research = Mock()
    agent.research.search.return_value = [SearchResult(
        title="Documentation", url="https://docs.pytest.org/",
        raw_content="pytest environment configuration",
    )]
    assert "result" in agent.tool("search_web", '{"query":"pytest environment"}')
    assert sum(len(e.content) for e in agent.evidence) <= 72_000


def test_identical_excerpts_reuse_ids_across_different_selections():
    agent = make_agent()
    agent.github.log.return_value = "short log\nHTTP 504"
    agent.cache.clear()
    first = agent.read_log(12)
    second = agent.read_log(12, start_line=1, line_count=60)
    assert first.id == second.id
    agent.github.log.assert_called_once()


def test_overlapping_sections_retain_only_new_numbered_lines():
    agent = make_agent()
    agent.github.log.return_value = "\n".join(f"progress {n}" for n in range(3000))
    agent.cache.clear()
    first = agent.read_log(12, start_line=1000, line_count=10)
    second = agent.read_log(12, start_line=1005, line_count=10)
    assert "L1005:" not in second.content
    assert "L1014: progress 1013" in second.content
    assert first.id in second.content
    covered = agent.read_log(12, start_line=1000, line_count=5)
    assert covered.id == first.id
    combined = agent.read_log(12, start_line=1008, line_count=6)
    assert combined.id not in {first.id, second.id}
    assert f"see {first.id}." in combined.content
    assert f"see {second.id}." in combined.content
    assert "L1008:" not in combined.content


def test_research_decision_records_skip_and_never_searches():
    agent = make_agent()
    agent.research = Mock()
    result = agent.tool("assess_research", json.dumps({
        "decision": "skip", "reason": "Python download HTTP 504 is directly observed; upstream cause is unknown.",
    }))
    assert result["result"]["matches"] == []
    assert agent.research_status["status"] == "not_needed"
    agent.research.search.assert_not_called()


def test_research_after_local_context_is_explicitly_reassessed():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Check the interpreter configuration."}
    agent.research = Mock()
    client = Mock()
    def reply(name, args):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            tool_calls=[SimpleNamespace(function=SimpleNamespace(name=name, arguments=json.dumps(args)))],
        ))])
    client.chat.completions.create.side_effect = [
        reply("assess_research", {"decision": "needs_local_context", "reason": "Need the interpreter configuration."}),
        reply("inspect_file", {"path": "pyproject.toml"}),
        reply("assess_research", {"decision": "skip", "reason": "Configuration explains the import failure."}),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=output(), tool_calls=[]))]),
    ]
    agent.github.file.return_value = "[project]"
    assert agent.diagnose(client, "deployment").status == "diagnosed"
    choices = [c.kwargs.get("tool_choice") for c in client.chat.completions.create.call_args_list]
    assert choices[0] == "auto"
    assert choices[2]["function"]["name"] == "assess_research"
    assert choices[-1] is None
    assert agent.research_status["status"] == "not_needed"


def test_supported_partial_diagnosis_preserves_unresolved_questions():
    agent = make_agent()
    raw = json.loads(output(summary="Observed Python setup failure [E1]."))
    raw["unknowns"] = ["Why the external download service timed out is not established."]
    assert agent.validate(json.dumps(raw)).unknowns == raw["unknowns"]


def test_investigation_starts_with_one_job_and_reports_actual_coverage():
    github = Mock()
    github.sanitize.side_effect = lambda value: value
    github.run.return_value = {"head_sha": "a" * 40, "name": "CI"}
    github.failed_jobs.return_value = ([
        {"id": n, "name": f"job-{n}", "conclusion": "failure"} for n in (12, 13, 14)
    ], False)
    github.log.return_value = "pytest\n##[error]ModuleNotFoundError: app"
    github.root_paths.return_value = ["pyproject.toml"]
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=output(), tool_calls=[])),
    ])
    settings = Settings(_env_file=None, azure_openai_endpoint="https://test.openai.azure.com", azure_openai_deployment="test")
    with patch("ci_investigator.agent.GitHub", return_value=github), patch("ci_investigator.agent.model_client") as model:
        model.return_value.__enter__.return_value = client
        result = investigate(settings, "org", "repo", "1")
    github.log.assert_called_once_with(12)
    assert result["coverage"]["primary_job_id"] == 12
    assert result["coverage"]["reviewed_job_ids"] == [12]
    assert result["coverage"]["listed_failed_jobs"] == 3
    assert result["research"]["status"] == "unavailable"
    client.chat.completions.create.assert_called_once()


def test_failed_research_decision_is_visible_and_does_not_prevent_run_diagnosis():
    agent = make_agent()
    agent.research = Mock()
    agent.research.search.side_effect = InvestigationError("research_unavailable", "Provider quota exhausted.")
    result = agent.tool("assess_research", json.dumps({
        "decision": "search", "reason": "Check package compatibility.", "query": "pytest compatibility",
    }))
    assert result["error"] == "research_unavailable"
    assert agent.research_status == {"status": "unavailable", "reason": "Provider quota exhausted."}
    assert agent.validate(output()).status == "diagnosed"


@pytest.mark.parametrize("tool_name,arguments,rounds", [
    ("read_job_log", '{"job_id":12}', 3),
    ("search_web", '{"query":"pytest imports"}', 4),
])
def test_model_rounds_are_bounded(tool_name, arguments, rounds):
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Read the missing failure context."}
    call = SimpleNamespace(id="call", function=SimpleNamespace(name=tool_name, arguments=arguments))
    message = SimpleNamespace(content=None, tool_calls=[call])
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=message)])
    with pytest.raises(InvestigationError, match="tool budget"):
        agent.diagnose(client, "deployment")
    assert client.chat.completions.create.call_count == rounds
    assert "tools" not in client.chat.completions.create.call_args.kwargs


def test_sufficient_evidence_can_finish_in_one_call_without_mandatory_assessment():
    agent = make_agent()
    agent.research = Mock()
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=output(), tool_calls=[]),
    )])
    assert agent.diagnose(client, "deployment").status == "diagnosed"
    client.chat.completions.create.assert_called_once()
    assert "tools" not in client.chat.completions.create.call_args.kwargs
    assert "tool_choice" not in client.chat.completions.create.call_args.kwargs
    assert agent.calls == 0
    agent.research.search.assert_not_called()


def test_unresolved_initial_answer_escalates_to_targeted_reads_within_total_budget():
    agent = make_agent()
    initial = json.dumps({
        "status": "insufficient_evidence", "summary": "Need the exact failing output.",
        "findings": [], "unknowns": ["What error appears near line 1500?"],
    })
    agent.github.log.return_value = "\n".join(
        "##[error]ModuleNotFoundError: app" if n == 1499 else f"progress {n}" for n in range(3000)
    )
    call = SimpleNamespace(function=SimpleNamespace(
        name="read_job_log", arguments='{"job_id":12,"start_line":1499,"line_count":3}',
    ))
    client = Mock()
    client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=initial, tool_calls=[]))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=output(["E2"], summary="Import failed [E2]."), tool_calls=[],
        ))]),
    ]
    budget = ModelBudget(Settings(_env_file=None))
    assert agent.diagnose(client, "deployment", budget).status == "diagnosed"
    requests = [item.kwargs for item in client.chat.completions.create.call_args_list]
    assert len(requests) == 3 and "tools" not in requests[0] and requests[1]["tools"]
    assessment = json.loads(requests[1]["messages"][1]["content"])["tool_results"][0]
    assert assessment["unknowns"] == ["What error appears near line 1500?"]
    assert agent.calls == 1 and budget.input_remaining >= 0 and budget.output_remaining >= 0


def test_missing_runtime_logs_abstain_without_futile_extra_model_or_tool_calls():
    agent = make_agent()
    agent.recovery_mode = True
    agent.research = Mock()
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=json.dumps({
            "status": "insufficient_evidence", "summary": "The original runtime output is missing.",
            "findings": [], "unknowns": ["The failing command cannot be established."],
        }), tool_calls=[]),
    )])
    assert agent.diagnose(client, "deployment").status == "insufficient_evidence"
    client.chat.completions.create.assert_called_once()
    assert agent.calls == 0
    agent.github.file.assert_not_called()
    agent.research.search.assert_not_called()


def test_invalid_initial_answer_is_an_error_not_an_automatic_quality_retry():
    agent = make_agent()
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
        message=SimpleNamespace(content=output(["E999"]), tool_calls=[]),
    )])
    with pytest.raises(InvestigationError, match="not retrieved"):
        agent.diagnose(client, "deployment")
    client.chat.completions.create.assert_called_once()


def test_stalled_reads_force_a_final_answer_without_hiding_evidence_gaps():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Read additional context."}
    call = SimpleNamespace(function=SimpleNamespace(name="read_job_log", arguments='{"job_id":12}'))
    repeated = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))])
    client = Mock()
    client.chat.completions.create.side_effect = [
        repeated, repeated,
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=output(), tool_calls=[],
        ))]),
    ]
    assert agent.diagnose(client, "deployment").status == "diagnosed"
    assert client.chat.completions.create.call_count == 3
    assert agent.calls == 2
    assert any(step["tool"] == "evidence_progress" for step in agent.steps)
    assert "tools" not in client.chat.completions.create.call_args.kwargs


def test_configuration_or_another_job_alone_cannot_confirm_primary_runtime_failure():
    agent = make_agent()
    agent.primary_job_id = 12
    config = agent.add("config", "file", "Workflow", "run: dotnet test")
    other = agent.add("log:13", "log", "Other job", "Assert.Equal() Failure", source_key="log:13")
    for evidence in (config, other):
        with pytest.raises(InvestigationError, match="primary job"):
            agent.validate(output([evidence.id], summary=f"Test failed [{evidence.id}]."))
    assert agent.validate(output([config.id], status="partial",
                                 summary=f"The workflow configures dotnet test [{config.id}].")).status == "partial"


def test_framework_assertion_and_mismatch_survive_noisy_incidental_errors():
    from ci_investigator.excerpts import source_excerpt

    text = (
        "##[group]Run tests\n" + "Error: unable to load optional source map\n" * 150
        + " FAIL tests/example.test.ts > normalizes input\n"
        + "AssertionError: values differ\nExpected: \"peel\"\nReceived: \"\"\n"
        + "routine cleanup\n" * 400 + "##[error]Process completed with exit code 1.\n"
    )
    excerpt = source_excerpt(text, 2200, focus_errors=True)
    assert 'Expected: "peel"' in excerpt and 'Received: ""' in excerpt
    assert "FAIL tests/example.test.ts" in excerpt and "##[group]Run tests" in excerpt
    compact = ModelBudget(Settings(_env_file=None)).excerpt(excerpt, 250, focus_errors=True)
    assert "Expected:" in compact and "Received:" in compact


def test_generic_exit_retains_its_command_and_preceding_diff_not_just_cleanup():
    from ci_investigator.excerpts import source_excerpt

    text = (
        "normal setup output\n" * 1000
        + "##[group]Run git diff --exit-code\ngit diff --exit-code\n"
        + "diff --git a/settings.yaml b/settings.yaml\n"
        + "-outdated-setting: true\n" + "unchanged context\n" * 20
        + "##[error]Process completed with exit code 1.\n"
        + "cleanup\n" * 200
    )
    excerpt = source_excerpt(text, 2200, focus_errors=True)
    assert "git diff --exit-code" in excerpt and "diff --git a/settings.yaml" in excerpt
    assert "-outdated-setting: true" in excerpt and "exit code 1" in excerpt


def test_focused_reads_cannot_squeeze_the_primary_error_out_of_final_context():
    agent = make_agent()
    agent.cache.clear()
    agent.evidence.clear()
    agent.source_entries.clear()
    lines = ["routine setup details " * 16 for _ in range(500)]
    lines[250] = "##[group]Run lint"
    lines[260] = "##[error]src/helpers.ts:239:15: Use new Object() instead of Object()"
    lines[270] = "##[error]Process completed with exit code 1."
    agent.github.log.return_value = "\n".join(lines)
    primary = agent.read_log(12)
    assert "Use new Object() instead of Object()" in primary.content
    agent.primary_job_id = 12
    for index in range(3):
        agent.add(f"file:{index}", "file", f"context-{index}.txt",
                  "\n".join(f"setting {n} " * 12 for n in range(100)), start_line=1, line_count=100)
    budget = ModelBudget(Settings(_env_file=None))
    messages = agent.model_messages(budget, 2900, [], tools=[])
    evidence = json.loads(messages[1]["content"])["evidence"]
    primary_text = next(item["content"] for item in evidence if item["id"] == primary.id)
    assert "Use new Object() instead of Object()" in primary_text
    assert budget.input_cost(messages, []) <= 2900


def test_input_budget_is_checked_before_a_paid_model_call():
    agent = make_agent()
    client = Mock()
    budget = ModelBudget(Settings(_env_file=None, model_max_input_tokens=1))
    with pytest.raises(InvestigationError, match="model-token budget"):
        agent.diagnose(client, "deployment", budget)
    client.chat.completions.create.assert_not_called()


def test_final_comparison_synthesis_reserves_space_for_evidence_not_unused_tools():
    agent = make_agent()
    agent.task = {"action": "check_later"}
    agent.add("log:13", "log", "Later matching job", "The same tests completed successfully.", scope="comparison")
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=output(["E1", "E2"]), tool_calls=[])),
    ])
    budget = ModelBudget(Settings(_env_file=None, model_max_input_tokens=3500, model_max_output_tokens=1500))
    assert agent.diagnose(client, "deployment", budget).status == "diagnosed"
    request = client.chat.completions.create.call_args.kwargs
    assert "tools" not in request and "tool_choice" not in request
    assert "ModuleNotFoundError: app" in request["messages"][1]["content"]
    assert "The same tests completed successfully." in request["messages"][1]["content"]
    assert budget.input_remaining >= 0


def test_comparison_concludes_early_when_another_tool_round_cannot_fit():
    agent = make_agent()
    agent.task = {"action": "check_later"}
    agent.add("log:13", "log", "Later matching job", "The matching job passed.", scope="comparison")
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=output(["E1", "E2"]), tool_calls=[])),
    ])
    budget = ModelBudget(Settings(_env_file=None, model_max_input_tokens=12_000))
    assert agent.diagnose(client, "deployment", budget).status == "diagnosed"
    client.chat.completions.create.assert_called_once()
    request = client.chat.completions.create.call_args.kwargs
    assert "tools" not in request
    assert json.loads(request["messages"][1]["content"])["tool_calls_remaining"] == 0
    assert agent.steps[-1]["tool"] == "model_budget"
    assert agent.steps[-1]["status"] == "limited"
    assert budget.input_remaining >= 0 and budget.output_remaining == 4500

def test_output_reservations_never_exceed_the_cumulative_budget():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Inspect the remaining evidence."}
    call = SimpleNamespace(id="call", function=SimpleNamespace(name="read_job_log", arguments='{"job_id":12}'))
    client = Mock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[call]))])
    budget = ModelBudget(Settings(_env_file=None, model_max_output_tokens=1600, model_max_round_output_tokens=1500))
    with pytest.raises(InvestigationError, match="tool budget"):
        agent.diagnose(client, "deployment", budget)
    assert [call.kwargs["max_completion_tokens"] for call in client.chat.completions.create.call_args_list] == [1500, 100]
    assert "tools" not in client.chat.completions.create.call_args.kwargs


def test_large_evidence_and_repeated_tools_leave_budget_for_a_final_diagnosis():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Inspect the specific source gap."}
    content = "setup starts\n" + "\n".join(f"line {n}: package {n * 17} retry {n % 7}" for n in range(5000)) + "\nHTTP 504 download failed"
    for job_id in (13, 14):
        agent.add(f"log:{job_id}", "log", f"log {job_id}", content)
    agent.add("web:1", "web", "Downloads", "Check external download failures.")
    agent.github.file.return_value = content
    agent.root_paths = [f"file-{n}.py" for n in range(150)]
    calls = [
        ("read_job_log", '{"job_id":12}'),
        ("inspect_file", '{"path":"pyproject.toml"}'),
        ("inspect_file", '{"path":"pyproject.toml"}'),
    ]
    client = Mock()
    client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=None, tool_calls=[SimpleNamespace(
                function=SimpleNamespace(name=name, arguments=args),
            )],
        ))])
        for name, args in calls
    ] + [SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=output(), tool_calls=[]))])]
    budget = ModelBudget(Settings(_env_file=None))

    assert agent.diagnose(client, "deployment", budget).status == "diagnosed"
    requests = [call.kwargs for call in client.chat.completions.create.call_args_list]
    assert len(requests) == 4
    assert sum(budget.input_cost(request["messages"], request.get("tools", [])) for request in requests) <= 20_000
    assert sum(request["max_completion_tokens"] for request in requests) <= 6000
    assert "tools" not in requests[-1] and "tool_choice" not in requests[-1]
    final = json.loads(requests[-1]["messages"][1]["content"])
    assert [entry["id"] for entry in final["evidence"]] == ["E1", "E2", "E3", "E4", "E5"]
    assert final["tool_results"][-1]["evidence_ids"] == ["E5"]
    assert "content" not in json.dumps(final["tool_results"])
    initial = json.loads(requests[0]["messages"][1]["content"])
    assert "omitted" in initial["evidence"][1]["content"]
    assert "HTTP 504 download failed" in initial["evidence"][1]["content"]
    agent.github.file.assert_called_once()


def test_log_compaction_preserves_failure_context_between_setup_and_cleanup():
    budget = ModelBudget(Settings(_env_file=None))
    text = (
        "runner startup\n" + "setup line\n" * 300
        + "##[error]Download Python failed: HTTP 504 Gateway Timeout\n"
        + "cleanup line\n" * 600 + "runner shutdown"
    )
    excerpt = budget.excerpt(text, 200, focus_errors=True)
    assert "HTTP 504 Gateway Timeout" in excerpt
    assert "runner startup" in excerpt
    assert "runner shutdown" in excerpt
    assert len(budget.encoding.encode(excerpt)) < 300


def test_log_overview_finds_middle_failure_and_its_step_before_truncating():
    github = Mock(owner="org", repo="repo")
    lines = [f"normal build progress {n}" for n in range(6000)]
    lines[3000] = "##[group]Download Python 3.15"
    lines[3020] = "##[error]Unexpected HTTP response: 504"
    github.log.return_value = "\n".join(lines)
    agent = Investigator(github, "a" * 40, [{"id": 12, "name": "tests", "run_id": "1"}], ["python"])

    evidence = agent.read_log(12)
    assert "L3001: ##[group]Download Python 3.15" in evidence.content
    assert "L3021: ##[error]Unexpected HTTP response: 504" in evidence.content
    assert "6000 lines" in evidence.content
    assert len(evidence.content) <= 14_000
    messages = agent.model_messages(ModelBudget(Settings(_env_file=None)), 5000, [])
    assert "Download Python 3.15" in messages[1]["content"]
    assert "HTTP response: 504" in messages[1]["content"]


def test_build_severity_markers_survive_incidental_passing_test_exceptions():
    github = Mock(owner="org", repo="repo")
    lines = []
    for n in range(80):
        lines.extend([f"Expected{n}Exception handled by a passing test",
                      f"[INFO] Tests run: 34, Failures: 0, Errors: 0 -- in Suite{n}",
                      *[f"passing test context {n} " + "routine detail " * 8 for _ in range(20)]])
    lines.extend([
        "##[group]Build with Maven",
        "[ERROR] Failed to execute goal maven-javadoc-plugin:3.11.2:javadoc",
        "[ERROR] /" + "source/module/" * 45 + "ToStringStyle.java:676: error: invalid entity &#x6D4B;",
        *["cleanup " + "routine detail " * 8 for _ in range(80)],
        "##[error]Process completed with exit code 1.",
    ])
    github.log.return_value = "\n".join(lines)
    agent = Investigator(github, "a" * 40, [{"id": 12, "name": "build", "run_id": "1"}], ["maven"])
    evidence = agent.read_log(12)
    assert "maven-javadoc-plugin" in evidence.content
    assert "invalid entity" in evidence.content
    assert len(evidence.content) <= 6000
    budget = ModelBudget(Settings(_env_file=None))
    compact = budget.excerpt(evidence.content, 350, focus_errors=True)
    assert "maven-javadoc-plugin" in compact
    assert "invalid entity" in compact


def test_followup_log_range_and_literal_search_recover_cached_omitted_context():
    agent = make_agent()
    lines = [f"normal progress {n}" for n in range(3000)]
    lines[1500] = "unusual dependency resolution detail"
    agent.github.log.return_value = "\n".join(lines)
    agent.cache.clear()
    overview = agent.read_log(12)
    assert "unusual dependency" not in overview.content

    result = agent.tool("read_job_log", '{"job_id":12,"start_line":1499,"line_count":5}')["result"]
    assert "L1501: unusual dependency resolution detail" in result["content"]
    assert result["id"] != overview.id
    assert result["id"] in agent.focused_evidence
    repeated = agent.tool("read_job_log", '{"job_id":12,"line_count":5,"start_line":1499}')["result"]
    assert repeated == result
    searched = agent.tool("read_job_log", '{"job_id":12,"query":"unusual dependency","line_count":6}')["result"]
    assert f"see {result['id']}" in searched["content"]
    assert "L1504: normal progress 1503" in searched["content"]
    assert "L1501: unusual dependency" in next(e.content for e in agent.evidence if e.id == result["id"])
    assert agent.tool("read_job_log", '{"job_id":12,"query":"normal.*progress"}')["error"] == "context_not_found"
    agent.github.log.assert_called_once_with(12)


def test_followup_file_reads_are_pinned_cached_and_recover_missing_middle():
    agent = make_agent()
    lines = [f"configuration setting {n}" for n in range(1000)]
    lines[500] = "target_setting = 'specific value'"
    agent.github.file.return_value = "\n".join(lines)
    overview = agent.tool("inspect_file", '{"path":"config.py"}')["result"]
    assert "target_setting" not in overview["content"]
    focused = agent.tool("inspect_file", '{"path":"config.py","query":"target_setting","line_count":5}')["result"]
    assert "L501: target_setting" in focused["content"]
    assert focused["id"] != overview["id"]
    agent.github.file.assert_called_once_with("config.py", "a" * 40)


@pytest.mark.parametrize("selection", [
    {"start_line": True}, {"start_line": 0}, {"start_line": 10000},
    {"line_count": 121}, {"query": "x", "start_line": 1},
    {"query": "x" * 121},
])
def test_followup_selection_rejects_invalid_ranges(selection):
    agent = make_agent()
    agent.github.log.return_value = "short log"
    result = agent.tool("read_job_log", json.dumps({"job_id": 12, **selection}))
    assert result["error"] == "invalid_range"
    assert len(agent.evidence) == 1


def test_long_single_line_failure_keeps_error_instead_of_only_prefix():
    agent = make_agent()
    agent.github.log.return_value = "progress " * 3000 + "HTTP 504 Gateway Timeout"
    agent.cache.clear()
    evidence = agent.read_log(12)
    assert "HTTP 504 Gateway Timeout" in evidence.content
    assert "line shortened" in evidence.content


def test_model_can_request_missing_lines_and_cite_the_new_evidence_within_budget():
    agent = make_agent()
    agent.task = {"action": "follow_up", "question": "Read the dependency-resolution error."}
    lines = [f"progress {n}" for n in range(3000)]
    lines[1500] = "dependency could not be resolved from the configured index"
    agent.github.log.return_value = "\n".join(lines)
    agent.cache.clear()
    agent.evidence.clear()
    agent.read_log(12)
    call = SimpleNamespace(function=SimpleNamespace(
        name="read_job_log", arguments='{"job_id":12,"start_line":1499,"line_count":5}',
    ))
    client = Mock()
    client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=None, tool_calls=[call]))]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=output(["E2"], summary="Dependency resolution failed [E2]"), tool_calls=[],
        ))]),
    ]
    budget = ModelBudget(Settings(_env_file=None))
    assert agent.diagnose(client, "deployment", budget).status == "diagnosed"
    final = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert "L1501: dependency could not be resolved" in final["evidence"][1]["content"]
    assert final["tool_results"] == [{
        "tool": "read_job_log", "arguments": call.function.arguments, "evidence_ids": ["E2"],
    }]
    assert budget.input_remaining >= 0 and budget.output_remaining >= 0
    agent.github.log.assert_called_once_with(12)
