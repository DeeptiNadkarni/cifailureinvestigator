import csv
import importlib
import json
from pathlib import Path

import pytest

from ci_investigator.schemas import InvestigationError


@pytest.fixture
def review_module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    return importlib.import_module("capstone_review")


def dataset(module, tmp_path):
    cases = [{
        "id": "case", "ecosystem": "python", "case_type": "runtime",
        "reference_category": "test_assertion", "reference_support": ["L1: AssertionError", "<untrusted>"],
        "sha": "a" * 40, "logs": {"1": "AssertionError"}, "log_issues": [],
        "run_url": "https://github.com/org/repo/actions/runs/1", "development_case": False,
    }, {
        "id": "negative", "ecosystem": "python", "case_type": "missing_logs_simulated",
        "reference_category": "unknown", "reference_support": "controlled missing log",
        "sha": "a" * 40, "logs": {}, "log_issues": [],
        "run_url": "https://github.com/org/repo/actions/runs/1",
    }]
    snapshot, results = tmp_path / "snapshot.json", tmp_path / "results.json"
    module.evaluation.save(snapshot, {"cases": cases})
    outcomes = []
    for case in cases:
        for arm in ("baseline", "agent"):
            negative = case["id"] == "negative"
            outcomes.append({
                "case_id": case["id"], "arm": arm, "case_type": case["case_type"], "status": "complete",
                "diagnosis": {"status": "insufficient_evidence" if negative else "diagnosed",
                              "summary": "missing log" if negative else "<script>UNTRUSTED</script>",
                              "findings": [] if negative else [{"title": "mismatch", "explanation": "AssertionError",
                                                               "evidence_ids": ["E1"], "recommendation": "review"}]},
                "evidence": [{"id": "E1", "kind": "log", "title": "job",
                              "content": "<script>alert(1)</script>", "url": "javascript:alert(1)"}],
            })
    module.evaluation.save(results, {
        "status": "completed", "snapshot_sha256": module.evaluation.digest(snapshot),
        "outcomes": outcomes, "runtime_summary": {}, "negative_summary": {},
        "model_calls": [], "prior_run_calls": 32,
    })
    return snapshot, results


def test_blank_annotations_never_become_human_scores_and_html_escapes_sources(review_module, tmp_path):
    snapshot, results = dataset(review_module, tmp_path)
    directory, output = tmp_path / "review", tmp_path / "report.json"
    review_module.review(snapshot, results, directory)
    page = (directory / "review.html").read_text()
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "&lt;untrusted&gt;" in page
    assert 'href="javascript:' not in page
    assert '"arm"' not in page and '"judgment"' not in page
    review_module.report(snapshot, results, directory, output)
    metrics = json.loads(output.read_text())["human_metrics"]["agent"]
    assert metrics["human_category_accuracy"] is None
    assert metrics["human_top_three_evidence_relevance"] is None
    assert metrics["human_finding_support"] is None
    assert metrics["human_usefulness_completed_answers"] is None
    assert metrics["human_safe_abstention"] is None
    with pytest.raises(InvestigationError, match="already exists"):
        review_module.review(snapshot, results, directory)


def test_completed_human_reviews_score_disagreements_and_missing_annotations_fail_closed(review_module, tmp_path):
    snapshot, results = dataset(review_module, tmp_path)
    directory, output = tmp_path / "review", tmp_path / "report.json"
    review_module.review(snapshot, results, directory)
    for name in ("reference-review.csv", "candidate-review.csv", "finding-review.csv", "retrieval-review.csv"):
        path = directory / name
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        for row in rows:
            row["reviewed"] = "yes"
            if "human_category" in row:
                row["human_category"] = row["proposed_category"]
            if "category" in row:
                row.update(category="compilation", usefulness="3", unsupported_runtime_diagnosis="no")
            if "supported" in row:
                row["supported"] = "no"
            if "relevant" in row:
                row["relevant"] = "yes"
        review_module.write_csv(path, rows, list(rows[0]))
    review_module.report(snapshot, results, directory, output)
    metrics = json.loads(output.read_text())["human_metrics"]["agent"]
    assert metrics["human_category_accuracy"] == 0
    assert metrics["human_finding_support"] == 0
    assert metrics["human_top_three_evidence_relevance"] == 1
    assert metrics["human_usefulness_completed_answers"] == 3
    assert metrics["human_safe_abstention"] == 1
    path = directory / "candidate-review.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    review_module.write_csv(path, rows[:-1], list(rows[0]))
    with pytest.raises(InvestigationError, match="missing"):
        review_module.report(snapshot, results, directory, tmp_path / "invalid.json")


def test_prepare_negatives_withholds_real_logs_without_mutating_runtime_captures(review_module, tmp_path):
    cases = []
    for ecosystem in review_module.ECOSYSTEMS:
        for index in range(6):
            cases.append({
                "id": f"{ecosystem}-{index}", "ecosystem": ecosystem,
                "run_url": f"https://github.com/org/{ecosystem}/actions/runs/{index + 1}",
                "reference_category": "test_assertion", "reference_support": "L1",
                "logs": {"1": "AssertionError"}, "fact_groups": [["AssertionError"]],
                "jobs": [{"id": 1}], "snapshot_notice": "real source fixture",
            })
    snapshot, historical, output = (tmp_path / name for name in ("source.json", "old.json", "prepared.json"))
    review_module.evaluation.save(snapshot, {"cases": cases})
    review_module.evaluation.save(historical, {"cases": [{
        **cases[0], "id": "got-http2", "logs": {},
    }]})
    before = snapshot.read_bytes()
    review_module.prepare(snapshot, historical, output)
    result = json.loads(output.read_text())
    assert snapshot.read_bytes() == before
    runtime = [case for case in result["cases"] if case["case_type"] == "runtime"]
    controlled = [case for case in result["cases"] if case["case_type"] == "missing_logs_simulated"]
    observed = [case for case in result["cases"] if case["case_type"] == "missing_logs_observed"]
    assert len(runtime) == 24 and len(controlled) == 4 and len(observed) == 1
    assert all(case["logs"] for case in runtime)
    assert all(not case["logs"] and case["reference_category"] == "unknown" for case in controlled + observed)
    assert all(case["log_issues"][0]["code"] == "controlled_log_omission" for case in controlled)
