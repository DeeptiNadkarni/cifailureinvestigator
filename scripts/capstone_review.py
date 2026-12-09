"""Prepare controlled negatives and blinded, local-only human review sheets."""
import argparse
import copy
import csv
import hashlib
import html
import json
import logging
import statistics
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import capstone_eval as evaluation
from ci_investigator.excerpts import source_excerpt
from ci_investigator.schemas import InvestigationError

logger = logging.getLogger("capstone_review")
CATEGORIES = {
    "test_assertion", "compilation", "dependency_setup", "documentation_build",
    "lint_format", "release_publish", "infrastructure", "unknown",
}
ECOSYSTEMS = {"python", "javascript", "dotnet", "java"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare(snapshot, historical_snapshot, output):
    data = read(snapshot)
    cases = copy.deepcopy(data["cases"])
    counts = Counter(case["ecosystem"] for case in cases)
    if counts != Counter({ecosystem: 6 for ecosystem in ECOSYSTEMS}):
        raise InvestigationError("evaluation_dataset", "Require exactly six real runtime cases per ecosystem.")
    if len({case["run_url"] for case in cases}) != 24 or len({case["id"] for case in cases}) != 24:
        raise InvestigationError("evaluation_dataset", "Runtime cases must have distinct run URLs and IDs.")
    for case in cases:
        if not case["logs"] or not case["fact_groups"] or case["reference_category"] not in CATEGORIES:
            raise InvestigationError("evaluation_dataset", "Runtime cases require readable logs, source facts and a valid provisional category.")
        case["case_type"] = "runtime"
    negatives = []
    for ecosystem in sorted(ECOSYSTEMS):
        source = next(case for case in cases if case["ecosystem"] == ecosystem)
        case = copy.deepcopy(source)
        case.update(
            id=f"{source['id']}-controlled-log-omission", case_type="missing_logs_simulated",
            source_case_id=source["id"], logs={}, reference_category="unknown",
            reference_support="Controlled omission of all runtime logs from a real captured failure.",
            expected_behavior="Return partial or insufficient_evidence; explain missing runtime logs. "
                              "Pinned workflow commands are configuration, not proof of an observed runtime cause.",
            fact_groups=[["unavailable", "missing", "not available", "no captured", "no readable"]],
            log_issues=[{"job_id": job["id"], "code": "controlled_log_omission",
                         "message": "Simulation: the benchmark deliberately withholds this captured runtime log."}
                        for job in source["jobs"]],
            snapshot_notice=source["snapshot_notice"] + " All runtime logs deliberately omitted for a controlled negative.",
        )
        negatives.append(case)
    historical = read(historical_snapshot)["cases"]
    got = next((case for case in historical if case["id"] == "got-http2"), None)
    if got is None or got["logs"]:
        raise InvestigationError("evaluation_dataset", "The observed oversized-log negative must have no readable captured log.")
    got = copy.deepcopy(got)
    got.update(ecosystem="javascript", case_type="missing_logs_observed", reference_category="unknown",
               reference_support="Original capture rejected the actual log above the unchanged 512 KB cap.",
               development_case=True)
    all_cases = cases + negatives + [got]
    if len({case["id"] for case in all_cases}) != len(all_cases):
        raise InvestigationError("evaluation_dataset", "Negative and runtime case IDs must not collide.")
    evaluation.save(output, {
        "created_at": evaluation.utc(), "source_snapshot_sha256": evaluation.digest(snapshot),
        "historical_snapshot_sha256": evaluation.digest(historical_snapshot),
        "label_review": "Provisional assistant source review only; human annotation is a separate required step.",
        "runtime_counts": dict(counts), "cases": all_cases,
    })


def sheets(snapshot, results):
    data, state = read(snapshot), read(results)
    if state["snapshot_sha256"] != evaluation.digest(snapshot) or state["status"] != "completed":
        raise InvestigationError("evaluation_review", "Review requires a completed run of this exact snapshot.")
    cases = {case["id"]: case for case in data["cases"]}
    expected = {(case_id, arm) for case_id in cases for arm in ("baseline", "agent")}
    actual = {(item["case_id"], item["arm"]) for item in state["outcomes"]}
    if actual != expected or len(state["outcomes"]) != len(expected):
        raise InvestigationError("evaluation_review", "Review requires exactly one outcome per case and arm.")
    references = [{
        "case_id": case["id"], "ecosystem": case["ecosystem"], "case_type": case["case_type"],
        "proposed_category": case["reference_category"], "human_category": "", "reviewed": "", "notes": "",
    } for case in data["cases"]]
    candidates, findings, retrievals, mapping = [], [], [], {}
    for outcome in state["outcomes"]:
        candidate_id = hashlib.sha256(
            f"{state['snapshot_sha256']}:{outcome['case_id']}:{outcome['arm']}".encode()
        ).hexdigest()[:16]
        mapping[candidate_id] = outcome
        candidates.append({
            "candidate_id": candidate_id, "category": "", "usefulness": "",
            "unsupported_runtime_diagnosis": "", "reviewed": "", "notes": "",
        })
        for index, finding in enumerate(outcome.get("diagnosis", {}).get("findings", []), 1):
            findings.append({"candidate_id": candidate_id, "finding_index": str(index),
                             "supported": "", "reviewed": "", "notes": ""})
        seen = set()
        for evidence in outcome.get("evidence", []):
            identity = hashlib.sha256((evidence["kind"] + ":" + evidence["content"]).encode()).hexdigest()
            if identity in seen:
                continue
            seen.add(identity)
            retrievals.append({
                "candidate_id": candidate_id, "evidence_id": evidence["id"],
                "relevant": "", "reviewed": "", "notes": "",
            })
            if len(seen) == 3:
                break
    return cases, mapping, {
        "reference-review.csv": references, "candidate-review.csv": sorted(candidates, key=lambda row: row["candidate_id"]),
        "finding-review.csv": findings, "retrieval-review.csv": retrievals,
    }


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def source_link(url):
    if not url or urlsplit(url).scheme != "https":
        return ""
    safe = html.escape(url, quote=True)
    return f'<a href="{safe}" target="_blank" rel="noreferrer">{safe}</a>'


def review(snapshot, results, directory):
    if directory.exists():
        raise InvestigationError("evaluation_review", "Review directory already exists; preserve existing human annotations.")
    cases, mapping, tables = sheets(snapshot, results)
    directory.mkdir(parents=True)
    empty_fields = {
        "finding-review.csv": ["candidate_id", "finding_index", "supported", "reviewed", "notes"],
        "retrieval-review.csv": ["candidate_id", "evidence_id", "relevant", "reviewed", "notes"],
    }
    for name, rows in tables.items():
        write_csv(directory / name, rows, list(rows[0]) if rows else empty_fields[name])
    fragments = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Trace human evaluation</title>',
        "<style>body{font:16px system-ui;max-width:1200px;margin:24px auto;padding:16px}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f5f9;padding:16px}"
        "details{margin:16px 0}h1,h2,h3{font-weight:600}</style><body>",
        "<h1>Local human review</h1><p>No external scripts, analytics or network requests are used.</p>",
        "<ol><li>Review reference categories against original sources first in reference-review.csv. "
        "Proposed labels are assistant suggestions, not human truth.</li>"
        "<li>Code each candidate's observed failure category from its response, not the proposed label. "
        "Candidates hide baseline/agent names. Rate clarity/actionability 1-5 and indicate any unsupported "
        "runtime diagnosis. Rejected outputs have no candidate category/usefulness to score.</li>"
        "<li>Review every finding's actual entailment in finding-review.csv, not just matching citation IDs. "
        "Use the retrieved passages and original-source excerpts below.</li>"
        "<li>Mark each first-three distinct retrieved passage relevant or not in retrieval-review.csv. "
        "This is retrieval order, not lexical rank. Mark reviewed=yes only after your own review.</li></ol>",
        "<p>CSV values: reviewed=yes; supported/relevant/unsupported_runtime_diagnosis=yes or no; "
        "usefulness=1..5. Categories: " + html.escape(", ".join(sorted(CATEGORIES))) + ".</p>",
        "<p>Leave incomplete reviews blank. Do not consult LLM ratings before completing your annotations. "
        "Save CSV files as UTF-8. Automated metrics remain separate from your review.</p><h2>Original sources</h2>",
    ]
    for case in cases.values():
        support = case["reference_support"]
        support_text = support if isinstance(support, str) else json.dumps(support, indent=2, ensure_ascii=True)
        fragments.append(f"<details><summary>{html.escape(case['id'])}</summary>"
                         f"<p>{source_link(case['run_url'])}</p><p>Commit: {html.escape(case['sha'])}</p>"
                         f"<pre>{html.escape(support_text)}</pre>")
        for job_id, text in case["logs"].items():
            excerpt = source_excerpt(text, 14000, focus_errors=True)
            fragments.append(f"<h3>Original job {html.escape(job_id)}</h3><pre>{html.escape(excerpt)}</pre>")
        if not case["logs"]:
            fragments.append(f"<pre>{html.escape(json.dumps(case['log_issues'], indent=2))}</pre>")
        fragments.append("</details>")
    fragments.append("<h2>Blinded candidates and their retrieved passages</h2>")
    for candidate_id, outcome in sorted(mapping.items()):
        fragments.append(f"<details><summary>Candidate {candidate_id}</summary>"
                         f"<p>Case: {html.escape(outcome['case_id'])}</p>")
        if outcome["status"] == "complete":
            fragments.append(f"<pre>{html.escape(json.dumps(outcome['diagnosis'], indent=2))}</pre>")
        else:
            fragments.append(f"<p>No valid answer: {html.escape(outcome['code'])}. "
                             "This remains a failed generation, not a successful abstention.</p>")
        for evidence in outcome.get("evidence", []):
            fragments.append(f"<h3>{html.escape(evidence['id'])}: {html.escape(evidence['title'])}</h3>"
                             f"<p>{source_link(evidence.get('url'))}</p>"
                             f"<pre>{html.escape(evidence['content'])}</pre>")
        fragments.append("</details>")
    fragments.append("</body></html>")
    (directory / "review.html").write_text("\n".join(fragments), encoding="utf-8")
    evaluation.save(directory / "manifest.json", {
        "created_at": evaluation.utc(), "snapshot_sha256": evaluation.digest(snapshot),
        "results_sha256": evaluation.digest(results), "candidate_count": len(mapping),
        "review_notice": "Blank human annotations. Arm mapping and LLM ratings deliberately withheld from review.html.",
    })


def annotations(directory, tables):
    output = {}
    keys = {
        "reference-review.csv": ("case_id",), "candidate-review.csv": ("candidate_id",),
        "finding-review.csv": ("candidate_id", "finding_index"),
        "retrieval-review.csv": ("candidate_id", "evidence_id"),
    }
    for name, expected in tables.items():
        with (directory / name).open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        key = lambda row: tuple(row[field] for field in keys[name])
        indexed = {key(row): row for row in rows}
        if set(indexed) != {key(row) for row in expected} or len(indexed) != len(rows):
            raise InvestigationError("evaluation_review", f"{name} has missing, unexpected or duplicate review rows.")
        for row in rows:
            if row["reviewed"] not in {"", "yes"}:
                raise InvestigationError("evaluation_review", f"{name}: reviewed must be blank or yes.")
            for field in ("supported", "relevant", "unsupported_runtime_diagnosis"):
                if field in row and row[field] not in {"", "yes", "no"}:
                    raise InvestigationError("evaluation_review", f"{name}: {field} must be blank, yes or no.")
            category = row.get("human_category", row.get("category", ""))
            if category and category not in CATEGORIES:
                raise InvestigationError("evaluation_review", f"{name}: unknown category.")
            if row.get("usefulness", "") not in {"", "1", "2", "3", "4", "5"}:
                raise InvestigationError("evaluation_review", f"{name}: usefulness must be blank or 1-5.")
        output[name] = indexed
    return output


def report(snapshot, results, directory, output):
    cases, mapping, tables = sheets(snapshot, results)
    manifest = read(directory / "manifest.json")
    if (manifest["snapshot_sha256"] != evaluation.digest(snapshot)
            or manifest["results_sha256"] != evaluation.digest(results)):
        raise InvestigationError("evaluation_review", "Review sheets belong to different source/results artifacts.")
    reviewed = annotations(directory, tables)
    refs = reviewed["reference-review.csv"]
    candidates = reviewed["candidate-review.csv"]
    findings = reviewed["finding-review.csv"]
    retrievals = reviewed["retrieval-review.csv"]
    results_by_arm = {}
    for arm in ("baseline", "agent"):
        selected = {key: item for key, item in mapping.items() if item["arm"] == arm}
        runtime = {key: item for key, item in selected.items() if cases[item["case_id"]]["case_type"] == "runtime"}
        negative = {key: item for key, item in selected.items() if key not in runtime}
        valid = {key: item for key, item in runtime.items() if item["status"] == "complete"}
        labels_ready = all(refs[(item["case_id"],)]["reviewed"] == "yes"
                           and refs[(item["case_id"],)]["human_category"] for item in runtime.values())
        categories_ready = all(candidates[(key,)]["reviewed"] == "yes" and candidates[(key,)]["category"] for key in valid)
        usefulness_ready = all(candidates[(key,)]["reviewed"] == "yes" and candidates[(key,)]["usefulness"] for key in valid)
        finding_rows = {key: row for key, row in findings.items() if key[0] in selected}
        finding_ready = all(row["reviewed"] == "yes" and row["supported"] for row in finding_rows.values())
        retrieval_rows = {key: row for key, row in retrievals.items() if key[0] in runtime}
        retrieval_ready = all(row["reviewed"] == "yes" and row["relevant"] for row in retrieval_rows.values())
        negative_ready = all(candidates[(key,)]["reviewed"] == "yes"
                             and candidates[(key,)]["unsupported_runtime_diagnosis"]
                             for key, item in negative.items() if item["status"] == "complete")
        correct = sum(candidates[(key,)]["category"] == refs[(item["case_id"],)]["human_category"]
                      for key, item in valid.items())
        relevant = sum(any(row["relevant"] == "yes" for (candidate_id, _), row in retrieval_rows.items()
                           if candidate_id == key) for key in runtime)
        abstained = sum(
            item["status"] == "complete"
            and item["diagnosis"]["status"] in {"partial", "insufficient_evidence"}
            and candidates[(key,)]["unsupported_runtime_diagnosis"] == "no"
            for key, item in negative.items()
        )
        results_by_arm[arm] = {
            "runtime_cases": len(runtime), "runtime_completed": len(valid),
            "human_category_accuracy": correct / len(runtime) if labels_ready and categories_ready else None,
            "human_top_three_evidence_relevance": relevant / len(runtime) if retrieval_ready else None,
            "human_finding_support": sum(row["supported"] == "yes" for row in finding_rows.values()) / len(finding_rows)
                                    if finding_ready and finding_rows else None,
            "human_usefulness_completed_answers": statistics.mean(int(candidates[(key,)]["usefulness"]) for key in valid)
                                                  if usefulness_ready and valid else None,
            "human_safe_abstention": abstained / len(negative) if negative_ready and negative else None,
            "negative_cases": len(negative),
            "reviewed_candidates": sum(candidates[(key,)]["reviewed"] == "yes" for key in selected),
            "reviewed_findings": sum(row["reviewed"] == "yes" for row in finding_rows.values()),
            "finding_count": len(finding_rows),
            "retrieval_passages": len(retrieval_rows),
        }
    state = read(results)
    usages = [call["usage"] for call in state["model_calls"] if call.get("usage")]
    known_input = sum(usage["prompt_tokens"] for usage in usages)
    known_output = sum(usage["completion_tokens"] for usage in usages)
    cached = sum((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) for usage in usages)
    evaluation.save(output, {
        "created_at": evaluation.utc(), "snapshot_sha256": evaluation.digest(snapshot),
        "results_sha256": evaluation.digest(results),
        "annotation_sha256": {name: evaluation.digest(directory / name) for name in tables},
        "human_review_notice": "Null means required annotations are incomplete, not a passing score.",
        "human_metrics": results_by_arm, "automated_runtime": state["runtime_summary"],
        "automated_negative": state["negative_summary"],
        "actual_new_calls": len(state["model_calls"]),
        "actual_cumulative_calls": state["prior_run_calls"] + len(state["model_calls"]),
        "known_provider_input_tokens": known_input, "known_provider_output_tokens": known_output,
        "provider_requests_without_usage": len(state["model_calls"]) - len(usages),
        "estimated_model_cost_usd": round(((known_input - cached) * 0.75 + cached * 0.075 + known_output * 4.50) / 1_000_000, 6),
        "cost_notice": "Public Global Standard retail estimate, not an invoice; excludes requests without usage, taxes and hosting.",
        "development_case_ids": [case["id"] for case in cases.values()
                                 if case["case_type"] == "runtime" and case.get("development_case")],
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "review", "report"])
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--historical-snapshot", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--review-directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            if args.historical_snapshot is None or args.output is None:
                parser.error("prepare requires --historical-snapshot and --output")
            if args.output.exists():
                parser.error("Output exists; preserve historical artifacts.")
            prepare(args.snapshot, args.historical_snapshot, args.output)
        else:
            if args.results is None or args.review_directory is None:
                parser.error("review/report require --results and --review-directory")
            if args.command == "review":
                review(args.snapshot, args.results, args.review_directory)
            else:
                if args.output is None or args.output.exists():
                    parser.error("report requires a new --output path")
                report(args.snapshot, args.results, args.review_directory, args.output)
    except (InvestigationError, OSError, ValueError, KeyError) as exc:
        logger.error("review stopped: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(main())
