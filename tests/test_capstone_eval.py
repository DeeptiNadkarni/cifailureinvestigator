import importlib.util
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
from openai import APIConnectionError

from ci_investigator.schemas import Diagnosis, Evidence, InvestigationError
from ci_investigator.config import Settings

spec = importlib.util.spec_from_file_location("capstone_eval", Path(__file__).parents[1] / "scripts" / "capstone_eval.py")
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


def diagnosis():
    return Diagnosis(
        status="diagnosed", summary="The test emits no suggestion for PEEEL [E1].",
        findings=[{"title": "Suggestion mismatch", "explanation": "PEEEL is present in the output.",
                   "evidence_ids": ["E1"], "recommendation": "Review the source."}],
    )


def test_fact_coverage_is_literal_and_citations_must_match():
    evidence = [Evidence(id="E1", kind="log", title="job", content="PEEEL")]
    result = evaluation.metrics(diagnosis(), evidence, [["peeel"], ["--RIPPE"]])
    assert result["observed_fact_coverage"] == 0.5
    assert result["fact_group_hits"] == [True, False]
    assert result["citation_validity"] is True
    assert evaluation.metrics(diagnosis(), [], [["peeel"]])["citation_validity"] is False


def test_no_claims_abstention_has_no_invalid_citation_ids():
    answer = Diagnosis(status="insufficient_evidence", summary="Runtime logs unavailable.", findings=[])
    result = evaluation.metrics(answer, [], [])
    assert result["citation_validity"] is True
    assert result["citation_reference_count"] == 0


def test_failed_generations_remain_in_denominators_and_missing_judges_not_passes():
    good = {"arm": "baseline", "status": "complete", "metrics": {"observed_fact_coverage": 1, "citation_validity": True},
            "elapsed_seconds": 2, "model_calls": 1}
    failed = {"arm": "baseline", "status": "error", "elapsed_seconds": 3, "model_calls": 1}
    summary = evaluation.summarize([good, failed])["baseline"]
    assert summary["completion_rate"] == 0.5
    assert summary["mean_fact_coverage"] == 0.5
    assert summary["judged"] == 0
    assert summary["judge_means"]["grounding"] is None


def test_cases_without_reference_facts_have_no_coverage_score_not_zero_or_a_crash():
    negative = {
        "arm": "agent", "status": "complete", "fact_group_count": 0,
        "metrics": {"observed_fact_coverage": None, "citation_validity": True},
        "elapsed_seconds": 1, "model_calls": 1,
    }
    failed_negative = {**negative, "status": "error"}
    del failed_negative["metrics"]
    result = evaluation.summarize([negative, failed_negative])["agent"]
    assert result["mean_fact_coverage"] is None
    assert result["completion_rate"] == 0.5
    runtime = {**negative, "fact_group_count": 2,
               "metrics": {"observed_fact_coverage": 0.5, "citation_validity": True}}
    assert evaluation.summarize([negative, failed_negative, runtime])["agent"]["mean_fact_coverage"] == 0.5
    historical_negative = {key: value for key, value in negative.items() if key != "fact_group_count"}
    assert evaluation.summarize([historical_negative])["agent"]["mean_fact_coverage"] is None


def test_missing_paired_judge_instructions_fail_before_any_provider_context(monkeypatch, tmp_path):
    settings = Settings(_env_file=None, azure_openai_endpoint="https://example.openai.azure.com",
                        azure_openai_deployment="test", azure_config_dir="isolated",
                        demo_limit_backend="azure", demo_storage_account_url="https://example.table.core.windows.net")
    monkeypatch.setattr(evaluation, "Settings", lambda **kw: settings)
    opened = []
    monkeypatch.setattr(evaluation, "model_client", lambda *args: opened.append(True))
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"cases": [{"id": "missing-judge-input"}]}))
    with pytest.raises(InvestigationError, match="expected_behavior"):
        evaluation.run(snapshot, tmp_path / "result.json", 6, paired_judges=True)
    assert not opened


def test_meter_blocks_request_beyond_approved_cap_and_preserves_usage(tmp_path):
    calls = []
    response = SimpleNamespace(model="actual-model", usage=None)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: calls.append(kw) or response)))
    state = {"model_calls": []}
    meter = evaluation.Meter(client, state, tmp_path / "result.json", 1)
    meter.create(model="test")
    with pytest.raises(InvestigationError, match="cap reached"):
        meter.create(model="test")
    assert len(calls) == 1
    assert state["model_calls"][0]["status"] == "complete"
    assert state["model_calls"][0]["model"] == "actual-model"


def test_failed_provider_requests_still_consume_cap_and_persist(tmp_path):
    def fail(**kwargs):
        raise APIConnectionError(request=SimpleNamespace())
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
    state = {"model_calls": []}
    output = tmp_path / "result.json"
    meter = evaluation.Meter(client, state, output, 1)
    with pytest.raises(APIConnectionError):
        meter.create(model="test")
    with pytest.raises(InvestigationError):
        meter.create(model="test")
    assert state["model_calls"][0]["status"] == "error"
    assert '"APIConnectionError"' in output.read_text()


def test_meter_enforces_session_cap_across_original_and_regression_runs(tmp_path):
    calls = []
    response = SimpleNamespace(model="actual-model", usage=None)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: calls.append(kw) or response)))
    state = {"model_calls": [], "prior_run_calls": 26, "session_max_calls": 27}
    meter = evaluation.Meter(client, state, tmp_path / "result.json", 7)
    meter.create(model="test")
    with pytest.raises(InvestigationError, match="cap reached"):
        meter.create(model="test")
    assert len(calls) == 1

def test_json_metadata_is_parsed_before_secret_redaction(monkeypatch):
    response = SimpleNamespace(returncode=0, stdout=b'{"private":false,"secret":false}', stderr=b"")
    monkeypatch.setattr(evaluation.subprocess, "run", lambda *args, **kwargs: response)
    github = evaluation.CaptureGitHub("org", "repo")
    try:
        assert github.api(github.prefix) == {"private": False, "secret": False}
    finally:
        github.close()


def test_snapshot_tools_cannot_escape_frozen_sources():
    case = {"run_url": "https://github.com/org/repo/actions/runs/1", "sha": "a" * 40,
            "logs": {"1": "FAILED real captured test"}, "files": {"config.txt": "fixed value"}}
    github = evaluation.SnapshotGitHub(case)
    try:
        assert github.log(1) == "FAILED real captured test"
        assert github.file("config.txt", "a" * 40) == "fixed value"
        with pytest.raises(InvestigationError, match="no new network"):
            github.log(2)
        with pytest.raises(InvestigationError, match="no new network"):
            github.file("config.txt", "b" * 40)
    finally:
        github.close()


def test_judge_rejects_invalid_ratings_and_extra_fields():
    with pytest.raises(ValueError):
        evaluation.Judgment.model_validate({"result": {"grounding": 6, "usefulness": 5, "uncertainty": 5}, "reason": "bad"})
    with pytest.raises(ValueError):
        evaluation.Judgment.model_validate({"result": {"grounding": 5, "usefulness": 5, "uncertainty": 5}, "reason": "ok", "winner": "agent"})


def test_admission_failure_closes_snapshot_without_provider_request(monkeypatch, tmp_path):
    closed = []
    github = SimpleNamespace(close=lambda: closed.append(True))
    settings = Settings(_env_file=None, azure_openai_endpoint="https://example.openai.azure.com",
                        azure_openai_deployment="test", azure_config_dir="isolated",
                        demo_limit_backend="azure", demo_storage_account_url="https://example.table.core.windows.net")
    monkeypatch.setattr(evaluation, "Settings", lambda **kw: settings)
    monkeypatch.setattr(evaluation, "SnapshotGitHub", lambda c: github)
    monkeypatch.setattr(evaluation, "make_agent", lambda *args: SimpleNamespace())
    monkeypatch.setattr(evaluation, "model_client", lambda *args: nullcontext(SimpleNamespace()))
    monkeypatch.setattr(evaluation, "DemoLimits", lambda *args: nullcontext(SimpleNamespace()))
    def busy(limits):
        raise InvestigationError("demo_busy", "Another action is active.")
    monkeypatch.setattr(evaluation, "admit", busy)
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"cases": [{"id": "real-case", "fact_groups": [["observed error"]]}]}))
    output = tmp_path / "result.json"
    with pytest.raises(InvestigationError, match="Another action"):
        evaluation.run(snapshot, output, 7)
    assert closed == [True]
    assert json.loads(output.read_text())["model_calls"] == []


def test_public_export_preserves_scores_and_omits_upstream_passages(tmp_path):
    results, snapshot, output = (tmp_path / name for name in ("raw.json", "snapshot.json", "public.json"))
    results.write_text(json.dumps({"outcomes": [{"status": "complete", "metrics": {"observed_fact_coverage": 0.5},
                      "evidence": [{"id": "E1", "content": "upstream source body"}],
                      "steps": [{"arguments": "source query"}]}]}))
    snapshot.write_text(json.dumps({"cases": [{"id": "case", "run_url": "https://github.com/org/repo/actions/runs/1",
                       "sha": "a" * 40, "captured_at": "now", "jobs": [], "log_issues": [],
                       "file_issues": [], "files": {"file.py": "source code"}, "logs": {"1": "log"}}]}))
    evaluation.export_public(results, snapshot, output)
    public = json.loads(output.read_text())
    assert public["outcomes"][0]["metrics"]["observed_fact_coverage"] == 0.5
    assert "upstream source body" not in output.read_text()
    assert "source code" not in output.read_text()
    assert public["source_provenance"][0]["file_paths"] == ["file.py"]


def test_multiple_historical_runs_count_actual_calls_once(tmp_path):
    original, regression = tmp_path / "original.json", tmp_path / "regression.json"
    evaluation.save(original, {"model_calls": [{}] * 26})
    evaluation.save(regression, {"model_calls": [{}] * 6, "prior_run_calls": 26})
    assert evaluation.prior_history([original, regression])[2] == 32
    with pytest.raises(InvestigationError, match="Duplicate"):
        evaluation.prior_history([original, original])


def test_temporary_evaluation_limit_does_not_relax_production_configuration(tmp_path):
    from ci_investigator.limits import DemoLimits
    with pytest.raises(ValueError):
        Settings(_env_file=None, demo_daily_limit=240)
    settings = evaluation.EvaluationSettings(
        _env_file=None, demo_daily_limit=240, demo_sqlite_path=str(tmp_path / "limits.sqlite3"),
        demo_daily_input_tokens=4_800_000, demo_daily_output_tokens=1_440_000,
    )
    with DemoLimits(settings, clock=lambda: 2000) as limits:
        limits.backend.mutate(lambda state: (setattr(state, "day", "1970-01-01"), setattr(state, "used", 60)))
        ticket = limits.admit()
        assert limits.status()["used"] == 61
        limits.release(ticket)
    assert Settings(_env_file=None).demo_daily_limit == 60


def test_expired_override_blocks_before_reading_or_mutating_shared_allowance():
    limits = SimpleNamespace(status=lambda: pytest.fail("Expired authorization must not touch the shared allowance"))
    with pytest.raises(InvestigationError, match="expired"):
        evaluation.admit(limits, "2000-01-01")


def test_latency_percentiles_use_nearest_rank_and_include_failures():
    outcomes = [{"arm": "baseline", "case_id": str(i), "status": "error", "model_calls": 1,
                 "elapsed_seconds": i, "replay_end_to_end_seconds": i + 60} for i in range(1, 25)]
    summary = evaluation.summarize(outcomes)["baseline"]
    assert summary["median_elapsed_seconds"] == 12.5
    assert summary["p95_elapsed_seconds"] == 23
    assert summary["median_replay_end_to_end_seconds"] == 72.5
    assert summary["completion_rate"] == 0


@pytest.mark.parametrize("invalid_judge", [False, True])
def test_paired_run_uses_one_blinded_judge_and_restores_candidate_mapping(monkeypatch, tmp_path, invalid_judge):
    settings = Settings(_env_file=None, azure_openai_endpoint="https://example.openai.azure.com",
                        azure_openai_deployment="test", azure_config_dir="isolated",
                        demo_limit_backend="azure", demo_storage_account_url="https://example.table.core.windows.net")
    evidence = [Evidence(id="E1", kind="log", title="job", content="PEEEL")]
    requests, releases = [], []
    pair = {"result": {
        "A": {"result": {"grounding": 3, "usefulness": 4, "uncertainty": 5}, "reason": "A evidence"},
        "B": {"result": {"grounding": 5, "usefulness": 5, "uncertainty": 4}, "reason": "B evidence"}},
        "reason": "Both independently judged"}
    if invalid_judge:
        pair["result"].pop("B")
    def create(**kwargs):
        requests.append(kwargs)
        content = json.dumps(pair) if len(requests) == 3 else diagnosis().model_dump_json()
        return SimpleNamespace(model="actual-model", usage=None,
                               choices=[SimpleNamespace(message=SimpleNamespace(content=content))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    class Agent:
        primary_job_id = 1
        calls = 0
        steps = []
        def __init__(self):
            self.evidence = evidence
        def model_messages(self, *args, **kwargs):
            return []
        def validate(self, content):
            return diagnosis()
        def diagnose(self, meter, deployment, budget):
            tokens = budget.reserve([], [])
            meter.create(model=deployment, messages=[], max_completion_tokens=tokens)
            return diagnosis()
    monkeypatch.setattr(evaluation, "Settings", lambda **kw: settings)
    monkeypatch.setattr(evaluation, "SnapshotGitHub", lambda case: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(evaluation, "make_agent", lambda *args: Agent())
    monkeypatch.setattr(evaluation, "model_client", lambda *args: nullcontext(client))
    monkeypatch.setattr(evaluation, "DemoLimits", lambda *args: nullcontext(SimpleNamespace(release=releases.append)))
    monkeypatch.setattr(evaluation, "admit", lambda *args: "ticket")
    snapshot, output = tmp_path / "snapshot.json", tmp_path / "result.json"
    evaluation.save(snapshot, {"cases": [{"id": "real-case", "fact_groups": [["PEEEL"]],
                                       "snapshot_notice": "frozen", "expected_behavior": "Report PEEEL mismatch"}]})
    evaluation.run(snapshot, output, 6, paired_judges=True)
    state = json.loads(output.read_text())
    assert len(requests) == len(releases) == state["admissions"] == 3
    if invalid_judge:
        assert all(item["judge_error"] == "ValidationError" for item in state["outcomes"])
        assert all("judgment" not in item for item in state["outcomes"])
        assert state["summary"]["agent"]["judged"] == 0
    else:
        assert state["outcomes"][0]["judgment"]["result"]["grounding"] == 3
        assert state["outcomes"][1]["judgment"]["result"]["grounding"] == 5
    payload = json.loads(requests[-1]["messages"][1]["content"])
    assert set(payload["candidates"]) == {"A", "B"}
    assert "arm" not in payload["candidates"]["A"]
    assert "JSON" in requests[-1]["messages"][0]["content"]
    assert state["status"] == "completed"
    if not invalid_judge:
        state["status"] = "stopped"
        state["error_code"] = "limits_unavailable"
        for item in state["outcomes"]:
            item.pop("judgment")
            item["judge_error"] = "BadRequestError"
        evaluation.save(output, state)
        requests.clear()
        def judge_only(**kwargs):
            requests.append(kwargs)
            return SimpleNamespace(model="actual-model", usage=None,
                                   choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(pair)))])
        client.chat.completions.create = judge_only
        resumed = tmp_path / "resumed.json"
        evaluation.run(snapshot, resumed, 6, paired_judges=True, resume_results=output)
        recovered = json.loads(resumed.read_text())
        assert len(requests) == 1
        assert len(recovered["model_calls"]) == 4
        assert len(recovered["outcomes"]) == 2
        assert all(item["previous_judge_errors"] == ["BadRequestError"] for item in recovered["outcomes"])
        assert recovered["status"] == "completed"
        assert json.loads(output.read_text())["status"] == "stopped"
        def release_failure(ticket):
            raise InvestigationError("limits_unavailable", "storage release failed")
        monkeypatch.setattr(evaluation, "DemoLimits", lambda *args: nullcontext(SimpleNamespace(release=release_failure)))
        interrupted = tmp_path / "release-failed.json"
        with pytest.raises(InvestigationError, match="storage release"):
            evaluation.run(snapshot, interrupted, 6, paired_judges=True, resume_results=output)
        persisted = json.loads(interrupted.read_text())
        assert all("judgment" in item for item in persisted["outcomes"])
        assert len(persisted["model_calls"]) == 4
        monkeypatch.setattr(evaluation, "DemoLimits", lambda *args: nullcontext(SimpleNamespace(release=releases.append)))
        state["outcomes"][1] = {
            "case_id": "real-case", "arm": "agent", "case_type": "runtime", "status": "started",
        }
        state["model_calls"] = state["model_calls"][:2]
        evaluation.save(output, state)
        def single_judge(**kwargs):
            requests.append(kwargs)
            return SimpleNamespace(model="actual-model", usage=None, choices=[
                SimpleNamespace(message=SimpleNamespace(content=json.dumps(pair["result"]["A"])))])
        client.chat.completions.create = single_judge
        accounted = tmp_path / "interrupted-accounted.json"
        evaluation.run(snapshot, accounted, 6, paired_judges=True, resume_results=output,
                       record_interrupted_failures=True)
        accounted_state = json.loads(accounted.read_text())
        assert accounted_state["outcomes"][1]["code"] == "interrupted_result_not_persisted"
        assert accounted_state["summary"]["agent"]["completed"] == 0
        assert accounted_state["summary"]["agent"]["missing_latency_count"] == 1
        assert len(accounted_state["model_calls"]) == 3
