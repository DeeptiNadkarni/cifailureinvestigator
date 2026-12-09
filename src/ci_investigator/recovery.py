import json
import re
from collections.abc import Callable
from typing import TYPE_CHECKING

import httpx
from .knowledge import detect_ecosystems
from .schemas import Diagnosis, Evidence, Finding, InvestigationError

if TYPE_CHECKING:
    from .agent import Investigator


def recover_evidence(agent: "Investigator", run: dict, failed: list[dict], notices: list[str]) -> tuple[Diagnosis, list[dict]]:
    github = agent.github
    run_id = agent.jobs[0]["run_id"]
    run_url = f"https://github.com/{github.owner}/{github.repo}/actions/runs/{run_id}"
    findings: list[Finding] = []
    next_steps: list[dict] = []
    agent.recovery_mode = True
    agent.primary_job_id = agent.jobs[0]["id"]

    def metadata(key: str, title: str, data: dict, url: str) -> Evidence:
        entry = agent.add(key, "metadata", title, github.sanitize(json.dumps(data, indent=2)), url)
        entry.retrieval_method = "Formatted GitHub API data. L numbers refer to this displayed record, not original log or source-file lines."
        return entry

    def attempt(name: str, read: Callable[[], Evidence]) -> Evidence | None:
        try:
            entry = read()
            agent.steps.append({"tool": name, "status": "complete", "detail": f"Recovered {entry.title}"})
            return entry
        except (InvestigationError, httpx.HTTPError) as exc:
            detail = exc.message if isinstance(exc, InvestigationError) else "GitHub connection/read failed; this source was not recovered."
            message = f"{name}: {detail}"
            notices.append(message)
            agent.steps.append({"tool": name, "status": "limited", "detail": message})
            return None

    def finding(entry: Evidence, title: str, explanation: str, recommendation: str):
        findings.append(Finding(title=title, explanation=explanation, evidence_ids=[entry.id], recommendation=recommendation))

    jobs = metadata("metadata:jobs", "Run and failed-job metadata", {
        "workflow": run.get("name"), "workflow_path": run.get("path"), "head_sha": agent.sha,
        "event": run.get("event"), "run_attempt": run.get("run_attempt"),
        "scope": "Up to three listed failed jobs. Step outcomes are reported only when retained; workflow configuration does not establish executed steps.",
        "jobs": [
            {"id": job["id"], "name": job["name"], "conclusion": job["conclusion"],
             "steps_available": bool(job.get("steps")),
             "steps": [
                 {key: step.get(key) for key in ("number", "name", "status", "conclusion")}
                 for step in (job.get("steps") or [])[:50]
             ]}
            for job in failed[:3]
        ],
    }, run_url)
    failed_steps = [
        f"{job['name']}: {step.get('name', 'unnamed step')}"
        for job in failed[:3] for step in (job.get("steps") or [])
        if step.get("conclusion") in {"failure", "timed_out", "startup_failure"}
    ]
    finding(jobs, "What GitHub still records",
            ("Retained failed steps: " + "; ".join(failed_steps))[:1500] if failed_steps
            else "GitHub records failed jobs, but does not retain a failing-step outcome in the sampled job metadata. A job failure is known; its exact failing command is not.",
            "Use the run/job links to check for additional retained details. Do not equate missing step metadata with a successful step.")

    check = attempt("recover_check", lambda: metadata(
        "metadata:check", f"Retained check output: {agent.jobs[0]['name']}",
        github.check_report(failed[0], agent.sha, run.get("check_suite_id")), f"{run_url}/job/{agent.primary_job_id}",
    ))
    if check:
        finding(check, "Retained check output and annotations",
                "The exact job-linked check was matched to this workflow suite and commit. Its retained output and up to 20 annotations are available in the cited record; a generic exit code is not a root cause.",
                "Use any specific annotation to narrow the investigation. If only an exit code remains, reproduce the configured checks rather than guessing which hook failed.")

    workflow_path = run.get("path") or ""
    agent.task["workflow_path"] = workflow_path[:200]
    if isinstance(workflow_path, str) and re.fullmatch(r"\.github/workflows/[A-Za-z0-9_./-]+\.ya?ml", workflow_path):
        workflow = attempt("recover_workflow", lambda: agent.inspect_file(workflow_path))
        if workflow:
            finding(workflow, "The workflow configuration is still inspectable",
                    f"Retrieved {workflow_path} at head commit {agent.sha}. This shows configured setup and checks, not which steps executed or failed; pull-request merge/checkout context may differ.",
                    "Inspect the cited workflow's actual commands and versions. Reproduction executes repository code and may modify files; use a trusted disposable checkout, not an unreviewed command from the internet.")
            commands = []
            for line in agent.files[workflow_path].splitlines():
                match = re.fullmatch(r"\s*(?:-\s*)?run:\s*(.+)", line)
                if match:
                    command = match[1].strip()
                    if len(command) <= 1000 and not command.startswith(("|", ">", "'", '"', "${{")):
                        commands.append(command)
            if commands:
                next_steps.append({
                    "title": "Review a configured workflow command",
                    "detail": "One inline command copied from the workflow; not proof it ran or failed. Review all workflow steps/scripts first, then reproduce the relevant check with its environment in a trusted disposable checkout. Commands execute repository code and can rewrite files; checkout/merge context may differ. Trace does not execute them.",
                    "command": commands[-1], "evidence_ids": [workflow.id],
                })
            else:
                next_steps.append({
                    "title": "Inspect the workflow's configured checks",
                    "detail": "Review the cited run steps, action versions and setup requirements. No single-line run command was extracted; do not substitute a generic test command. Review code before reproducing in a disposable checkout.",
                    "evidence_ids": [workflow.id],
                })
    else:
        notices.append("A supported workflow file path was not available; no workflow filename was guessed.")
        agent.steps.append({"tool": "recover_workflow", "status": "limited", "detail": notices[-1]})

    changes: dict = {}

    def read_changes() -> Evidence:
        changes.update(github.commit_changes(agent.sha))
        return metadata("metadata:changes", "Changed files at the run head commit", changes,
                        f"https://github.com/{github.owner}/{github.repo}/commit/{agent.sha}")

    commit = attempt("recover_commit_changes", read_changes)
    if commit:
        names = ", ".join(item["filename"] for item in changes["files"] if isinstance(item.get("filename"), str))
        finding(commit, "Changed files to review, not proven culprits",
                ("Files returned on the first commit-file page: " + (names or "none") + ". This may not be the full pull-request diff, and changes alone do not prove causation.")[:1900],
                "Compare the changed code and tests with the configured check. Keep formatting, dependency-lock, setup and test failures separate until runtime evidence distinguishes them.")

    try:
        agent.root_paths = github.root_paths(agent.sha)
        agent.steps.append({"tool": "recover_root_files", "status": "complete", "detail": "Recovered root file names at the fixed commit."})
    except (InvestigationError, httpx.HTTPError) as exc:
        detail = exc.message if isinstance(exc, InvestigationError) else "GitHub connection/read failed; root files were not recovered."
        notices.append(f"recover_root_files: {detail}")
        agent.steps.append({"tool": "recover_root_files", "status": "limited", "detail": notices[-1]})
    agent.ecosystems = detect_ecosystems(agent.root_paths, "\n".join(agent.files.values()))
    candidates = [".pre-commit-config.yaml", ".pre-commit-config.yml", "pyproject.toml", "package.json", "pom.xml", "global.json"]
    config_ids = []
    hooks = []
    for path in [path for path in candidates if path in agent.root_paths][:2]:
        config = attempt("recover_configuration", lambda path=path: agent.inspect_file(path))
        if config:
            config_ids.append(config.id)
            if path in {".pre-commit-config.yaml", ".pre-commit-config.yml"}:
                hooks.extend(re.findall(r"""(?m)^\s*-\s*id:\s*['"]?([A-Za-z0-9_.-]+)['"]?(?:\s|$)""", agent.files[path]))
    if config_ids:
        findings.append(Finding(
            title="Pinned project checks and dependencies",
            explanation="The cited project configuration was read at the same head commit. Use its hook IDs, package versions and check settings to make the next investigation specific; configuration alone does not establish a failure.",
            evidence_ids=config_ids,
            recommendation="Inspect the configured hooks and workflow command before reproducing. Review repository code first and use a disposable checkout, since checks can execute code or rewrite files.",
        ))
        next_steps.append({
            "title": "Narrow the configured checks, not the exit code",
            "detail": ("Hook IDs sampled from the pinned pre-commit configuration: " + ", ".join(list(dict.fromkeys(hooks))[:12]) + ". Reproduce in a reviewed disposable checkout and use the fresh hook output to identify the failing check; do not assume any listed hook failed.")[:1900] if hooks
            else "Use the cited package/check configuration to match the workflow's versions and dependencies before reproduction. Do not guess a failing package or check from the job outcome alone.",
            "evidence_ids": config_ids,
        })
    if commit:
        next_steps.append({
            "title": "Relate fresh check output to the changed files",
            "detail": ("Review these retrieved commit files only after narrowing the failed check: " + names + ". A changed file is not proof of the cause, and this may not be the complete PR diff.")[:1900],
            "evidence_ids": [commit.id],
        })
    if not next_steps:
        next_steps.append({
            "title": "Recover the missing runtime evidence",
            "detail": "Only run/job metadata survived the bounded reads. Follow the source-specific access errors and links; ask a maintainer for retained output or a permitted rerun. Trace cannot restore deleted output or responsibly invent a failing command.",
            "evidence_ids": [jobs.id],
        })
    notices.append("Evidence recovery: primary logs are unavailable. Configuration and changed files describe context, not a confirmed failing step or cause.")
    return Diagnosis(
        status="partial",
        summary=f"Recovered the failed run's metadata [{jobs.id}] and available check/configuration/change evidence. The failure is recorded, but the root cause remains unconfirmed because primary job logs are unavailable.",
        findings=findings[:5],
        unknowns=[
            "The original error output and exact failing command or hook may no longer be recoverable.",
            "Whether the commit changes caused the failure, or setup/environment/check configuration was responsible.",
        ],
    ), next_steps[:3]
