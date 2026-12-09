"""Public read-only source capture helper; never runs upstream code or a model."""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from capstone_eval import CaptureGitHub, digest, gh_read, save, utc
from ci_investigator.github import MAX_API_BYTES, parse_run_url
from ci_investigator.schemas import InvestigationError

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local" / "expanded-eval"
SELECTION = LOCAL / "selection.json"


def state():
    LOCAL.mkdir(parents=True, exist_ok=True)
    if SELECTION.exists():
        return json.loads(SELECTION.read_text(encoding="utf-8"))
    return {
        "created_at": utc(),
        "sampling": "Purposive public repository sampling, not independent or representative; newest five failed runs per repository first. No AI output used for selection.",
        "label_review": "PROVISIONAL assistant source review only; not human reviewed.",
        "inspected_runs": [], "repository_queries": [], "issues": [],
        "negatives": [{
            "run_url": "https://github.com/sindresorhus/got/actions/runs/38352237855",
            "code": "content_too_large",
            "source": "Existing frozen evaluation/snapshot.json; excluded from readable-runtime positives.",
        }],
    }


def persist(data):
    data["updated_at"] = utc()
    for attempt in range(5):
        try:
            save(SELECTION, data)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.3 * (attempt + 1))


def issue(data, url, exc, **details):
    data["issues"].append({"run_url": url, "code": getattr(exc, "code", type(exc).__name__),
                           "message": getattr(exc, "message", "Capture failed; no response body retained."),
                           **details})


def capture(ecosystem, repo, run, data):
    url = run["html_url"]
    entry = next((r for r in data["inspected_runs"] if r["run_url"] == url), None)
    if entry and entry["status"] != "inspecting":
        return
    if entry is None:
        if len(data["inspected_runs"]) >= 60:
            raise RuntimeError("60 inspected-run cap reached")
        entry = {"run_url": url, "ecosystem": ecosystem, "status": "inspecting"}
        data["inspected_runs"].append(entry)
    persist(data)
    owner, name, run_id = parse_run_url(url)
    github = CaptureGitHub(owner, name)
    try:
        github.ensure_public()
        metadata = github.run(run_id)
        if metadata.get("conclusion") != "failure":
            raise InvestigationError("not_failed", "Run is not currently concluded failure.")
        sha = metadata["head_sha"]
        if not re.fullmatch("[a-fA-F0-9]{40}", sha):
            raise InvestigationError("invalid_commit", "A fixed SHA is required.")
        failed, truncated = github.failed_jobs(run_id)
        if not failed:
            raise InvestigationError("snapshot_jobs", "No actual failed jobs returned in latest-attempt jobs.")
        logs, jobs, log_issues = {}, [], []
        for job in failed[:3]:
            jobs.append({k: job[k] for k in ("id", "name", "conclusion")} | {"run_id": run_id})
            try:
                logs[str(job["id"])] = github.log(job["id"])
            except Exception as exc:
                record = {"job_id": job["id"], "code": getattr(exc, "code", type(exc).__name__),
                          "message": getattr(exc, "message", "Capture failed; no response retained.")}
                log_issues.append(record)
                issue(data, url, exc, job_id=job["id"])
        if not any(log.strip() for log in logs.values()):
            entry["status"] = "excluded_no_readable_runtime_log"
            data["negatives"].append({"run_url": url, "issues": log_issues})
            return
        root_paths = github.root_paths(sha)
        root_manifest = next((p for p in {
            "python": ["pyproject.toml", "setup.cfg", "setup.py"],
            "javascript": ["package.json"],
            "dotnet": ["Directory.Build.props", "Directory.Packages.props", "global.json"],
            "java": ["pom.xml"],
        }[ecosystem] if p in root_paths), None)
        paths = [metadata.get("path", ""), root_manifest]
        if ecosystem == "dotnet" and "Build.ps1" in root_paths:
            paths.append("Build.ps1")
        files, file_issues = {}, []
        for path in dict.fromkeys(p for p in paths if p):
            try:
                files[path] = github.file(path, sha)
            except Exception as exc:
                record = {"path": path, "code": getattr(exc, "code", type(exc).__name__),
                          "message": getattr(exc, "message", "File capture failed; no response retained.")}
                file_issues.append(record)
                issue(data, url, exc, path=path)
        case = {
            "id": f"{ecosystem}-{owner}-{name}-{run_id}".lower(),
            "ecosystem": ecosystem, "run_url": url, "captured_at": utc(), "sha": sha,
            "workflow": metadata.get("name", ""), "jobs": jobs, "jobs_truncated": truncated,
            "logs": logs, "files": files, "root_paths": root_paths,
            "log_issues": log_issues, "file_issues": file_issues,
            "public_visibility": "public",
            "metadata_provenance": {
                "repository_endpoint": f"repos/{repo}", "public_checked_at": utc(),
                "run_endpoint": f"repos/{repo}/actions/runs/{run_id}",
                "run_id": metadata["id"], "run_attempt": metadata.get("run_attempt"),
                "created_at": metadata.get("created_at"), "conclusion": metadata["conclusion"],
                "workflow_path": metadata.get("path"),
                "capture_transport": "gh api read-only; inherited bounded/redacted capture",
            },
            "snapshot_notice": "Bounded, redacted real logs and pinned files; evidence L<n> labels refer to lines in these captured sources.",
        }
        destination = LOCAL / f"{case['id']}.json"
        save(destination, case)
        entry.update(status="candidate_readable", candidate_file=destination.name)
        print(f"\nCANDIDATE {case['id']} {url} FILES {list(files)}", flush=True)
        show(case)
    except Exception as exc:
        issue(data, url, exc)
        entry["status"] = "capture_failed"
        print(f"FAILED {url}: {getattr(exc, 'code', type(exc).__name__)}", flush=True)
    finally:
        github.close()
        persist(data)


def show(case):
    pattern = re.compile(r"##\[error\]|error[: ]|failed|failure|exception|assertion|invalid|missing|not found|ERR!|npm error|✖|×", re.I)
    for job in case["jobs"]:
        text = case["logs"].get(str(job["id"]))
        if not text:
            continue
        lines = text.splitlines()
        matches = [i for i, line in enumerate(lines) if pattern.search(line)]
        indices = sorted({j for i in matches[-20:] for j in range(max(0, i - 1), min(len(lines), i + 2))})
        print(f"JOB {job['id']} {job['name']} bytes={len(text.encode())} lines={len(lines)}", flush=True)
        for i in indices:
            print(f"L{i+1}: {lines[i][:550]}", flush=True)


def finalize():
    manifest_path = ROOT / "evaluation" / "expanded-cases.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    original = json.loads((ROOT / "evaluation" / "snapshot.json").read_text(encoding="utf-8"))
    frozen = {c["id"]: c for c in original["cases"]}
    data = state()
    cases = []
    for definition in manifest["cases"]:
        case = frozen.get(definition["id"])
        if case is None:
            case = json.loads((LOCAL / f"{definition['id']}.json").read_text(encoding="utf-8"))
        else:
            case = dict(case)
            owner, repo, run_id = parse_run_url(case["run_url"])
            github = CaptureGitHub(owner, repo)
            try:
                github.ensure_public()
                run = github.run(run_id)
                if run["head_sha"] != case["sha"] or run["conclusion"] != "failure":
                    raise RuntimeError("Frozen metadata mismatch")
                case["public_visibility"] = "public"
                case["metadata_provenance"] = {
                    "capture_source": "evaluation/snapshot.json unchanged frozen real capture",
                    "source_snapshot_sha256": digest(ROOT / "evaluation" / "snapshot.json"),
                    "public_checked_at": utc(), "run_id": run["id"],
                    "run_attempt": run.get("run_attempt"), "conclusion": run["conclusion"],
                    "workflow_path": run.get("path"),
                }
            finally:
                github.close()
        owner, repo, _ = parse_run_url(case["run_url"])
        github = CaptureGitHub(owner, repo)
        try:
            github.ensure_public()
            for path in definition["files"]:
                if path not in case["files"] and not any(item["path"] == path for item in case["file_issues"]):
                    try:
                        case["files"][path] = github.file(path, case["sha"])
                    except Exception as exc:
                        issue(data, case["run_url"], exc, path=path)
                        case["file_issues"].append({
                            "path": path, "code": getattr(exc, "code", type(exc).__name__),
                            "message": getattr(exc, "message", "File capture failed; no response retained."),
                        })
            if definition["id"] not in frozen:
                save(LOCAL / f"{definition['id']}.json", case)
        finally:
            github.close()
            persist(data)
        assert any(v.strip() for v in case["logs"].values()), definition["id"]
        available = "\n".join([*case["logs"].values(), *case["files"].values()]).lower()
        assert all(group and any(term.lower() in available for term in group) for group in definition["fact_groups"]), definition["id"]
        for support in definition["reference_support"]:
            primary = next(j for j in case["jobs"] if str(j["id"]) in case["logs"])
            assert str(support["job_id"]) == str(primary["id"]), definition["id"]
            text = case["logs"][str(support["job_id"])]
            for line in support["lines"]:
                assert 1 <= line <= len(text.splitlines()), definition["id"]
            assert support["observed"] in text, definition["id"]
            assert any(support["observed"] in text.splitlines()[line - 1] for line in support["lines"]), definition["id"]
        cases.append({**case, **{k: v for k, v in definition.items() if k != "files"}})
    assert len(cases) == 24 and len({c["run_url"] for c in cases}) == 24
    assert all(sum(c["ecosystem"] == ecosystem for c in cases) == 6 for ecosystem in ("python", "javascript", "dotnet", "java"))
    save(LOCAL / "snapshot.json", {"captured_at": utc(), "manifest_sha256": digest(manifest_path), "cases": cases})
    selected = {c["run_url"] for c in cases}
    for record in data["inspected_runs"]:
        record["selected"] = record["run_url"] in selected
        if record["selected"]:
            record["previous_status"] = record["status"]
            record["status"] = "selected_readable"
        elif record["status"] == "candidate_readable":
            record["status"] = "excluded_purposive_quota_or_redundant_phase"
        elif record["status"] == "excluded_no_readable_runtime_log" and not any(
            item.get("run_url") == record["run_url"] for item in data["issues"]
        ):
            data["issues"].append({
                "run_url": record["run_url"], "code": "snapshot_jobs",
                "message": "Initial capture returned no sampled failed jobs and no readable logs.",
            })
    for problem in data["issues"]:
        if problem["code"] == "UnicodeEncodeError":
            problem["phase"] = "console_summary"
            problem["message"] = "Console summary encoding failed after candidate JSON was persisted; retained sources were subsequently reviewed and verified."
            problem["recovered_from_persisted_candidate"] = problem["run_url"] in selected
    data["new_distinct_runs_inspected"] = len(data["inspected_runs"])
    data["reused_development_captures"] = [c["run_url"] for c in cases if c["development_case"]]
    data["inspection_scope"] = (
        f"{len(data['inspected_runs'])} newly inspected candidate runs; "
        f"{len(data['reused_development_captures'])} pre-existing frozen development captures "
        "reused without recapturing logs. No additional candidate inspection after quotas were filled."
    )
    data["selected_counts"] = {e: sum(c["ecosystem"] == e for c in cases) for e in ("python", "javascript", "dotnet", "java")}
    persist(data)
    print(json.dumps(data["selected_counts"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["scan", "show", "finalize"])
    parser.add_argument("--ecosystem")
    parser.add_argument("--repo")
    parser.add_argument("--candidate")
    parser.add_argument("--workflow")
    parser.add_argument("--take", type=int, default=5)
    parser.add_argument("--skip", type=int, default=0)
    parser.add_argument("--before")
    args = parser.parse_args()
    if args.command == "scan":
        data = state()
        workflow = f"workflows/{args.workflow}/" if args.workflow else ""
        query = f"repos/{args.repo}/actions/{workflow}runs?status=failure&per_page=5"
        if args.before:
            from urllib.parse import quote
            query += "&created=" + quote("<" + args.before, safe="")
        try:
            runs = json.loads(gh_read(query, MAX_API_BYTES, sanitize=False))["workflow_runs"]
            data["repository_queries"].append({"repo": args.repo, "endpoint": query, "at": utc(), "returned": len(runs)})
            persist(data)
            for run in runs[args.skip:args.skip + args.take]:
                capture(args.ecosystem, args.repo, run, data)
        except Exception as exc:
            issue(data, args.repo, exc, phase="listing")
            persist(data)
            raise
    elif args.command == "show":
        show(json.loads((LOCAL / f"{args.candidate}.json").read_text(encoding="utf-8")))
    else:
        finalize()
