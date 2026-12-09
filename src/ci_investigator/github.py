import base64
import re
import time
from datetime import datetime
from urllib.parse import quote, urlsplit

import httpx

from .schemas import InvestigationError

MAX_API_BYTES = 1_000_000
MAX_LOG_BYTES = 512_000
MAX_FILE_BYTES = 48_000
API = "https://api.github.com"
RUN_PATTERN = re.compile(
    r"https://github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"([A-Za-z0-9_.-]{1,100})/actions/runs/([1-9][0-9]{0,19})/?"
    r"(?:/attempts/[1-9][0-9]{0,5}/?)?"
)


def parse_run_url(url: str) -> tuple[str, str, str]:
    match = RUN_PATTERN.fullmatch(url.strip())
    if not match or match[2] in {".", ".."}:
        raise InvestigationError("invalid_url", "Paste a public github.com owner/repository/actions/runs/123 URL.")
    if "/attempts/" in url:
        raise InvestigationError("invalid_url", "Use the run URL without /attempts; this MVP investigates the latest attempt.")
    return match[1], match[2], match[3]


def redact(text: str) -> str:
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    text = re.sub(r"(?i)\b(?:gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|tvly-[A-Za-z0-9_-]+|Bearer\s+[A-Za-z0-9._~+/-]+=*)", "[REDACTED]", text)
    text = re.sub(
        r"""(?im)((?:["']?(?:api[_-]?key|(?:access[_-]?)?token|password|(?:client[_-]?)?secret|authorization|connectionstring)["']?)\s*[=:]\s*)(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;]+)""",
        r"\1[REDACTED]", text,
    )
    text = re.sub(r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----", "[REDACTED PRIVATE KEY]", text, flags=re.S)
    return text


def trusted_log_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        return (
            parsed.scheme == "https"
            and not parsed.username and not parsed.password
            and parsed.port in (None, 443)
            and not parsed.fragment
            and (
                host == "pipelines.actions.githubusercontent.com"
                or host.endswith(".actions.githubusercontent.com")
                # GitHub Actions' dedicated Azure blob accounts, not arbitrary Azure tenants.
                or bool(re.fullmatch(r"productionresultssa[0-9]+\.blob\.core\.windows\.net", host))
            )
        )
    except ValueError:
        return False


class GitHub:
    def __init__(self, owner: str, repo: str, token: str = "", transport=None):
        self.owner, self.repo = owner, repo
        self.prefix = f"/repos/{owner}/{repo}"
        self.client = httpx.Client(
            timeout=httpx.Timeout(20, connect=5), follow_redirects=False,
            transport=transport, trust_env=False,
        )
        self.headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.public = False
        self.deadline = time.monotonic() + 180
        self.token = token

    def check_deadline(self):
        if time.monotonic() > self.deadline:
            raise InvestigationError("investigation_timeout", "The three-minute investigation budget was reached.", 504)

    def sanitize(self, text: str) -> str:
        if self.token:
            text = text.replace(self.token, "[REDACTED]")
        return redact(text)

    def close(self):
        self.client.close()

    def _read(self, url: str, limit: int, headers: dict) -> bytes:
        self.check_deadline()
        deadline = time.monotonic() + 30
        with self.client.stream("GET", url, headers=headers) as response:
            if response.status_code != 200:
                status = response.status_code
                message = {
                    401: "GitHub rejected the server-side credential. Check whether the token is invalid, expired or revoked, and replace it in Key Vault if needed.",
                    403: "GitHub denied access or rate limited this request. Public logs may require a server-side GitHub token.",
                    404: "GitHub could not find this public run, file, or retained log.",
                    429: "GitHub rate limit reached. Try again later.",
                }.get(status, "GitHub could not complete this read request.")
                raise InvestigationError("github_error", f"{message} (GitHub HTTP {status}.)", 502)
            data = bytearray()
            for chunk in response.iter_bytes(chunk_size=16_384):
                self.check_deadline()
                if time.monotonic() > deadline:
                    raise InvestigationError("github_timeout", "GitHub download exceeded the 30-second budget.", 504)
                data.extend(chunk)
                if len(data) > limit:
                    raise InvestigationError("content_too_large", "GitHub content exceeds the investigation size limit.", 422)
            return bytes(data)

    def api(self, path: str):
        import json
        if not self.public and path != self.prefix:
            raise InvestigationError("private_repository", "Repository must be confirmed public first.", 403)
        try:
            return json.loads(self._read(API + path, MAX_API_BYTES, self.headers))
        except (ValueError, KeyError) as exc:
            raise InvestigationError("github_response", "GitHub returned an unexpected response.", 502) from exc

    def ensure_public(self):
        metadata = self.api(self.prefix)
        if metadata.get("private") is not False or metadata.get("visibility") != "public":
            raise InvestigationError("private_repository", "Only public GitHub repositories are supported.", 403)
        self.public = True

    def run(self, run_id: str):
        return self.api(f"{self.prefix}/actions/runs/{run_id}")

    def failed_jobs(self, run_id: str):
        jobs, truncated = self.jobs(run_id)
        failed = [j for j in jobs if j.get("conclusion") in {"failure", "timed_out", "action_required", "startup_failure"}]
        return failed, truncated

    def jobs(self, run_id: str):
        data = self.api(f"{self.prefix}/actions/runs/{run_id}/jobs?per_page=100&filter=latest")
        jobs = data.get("jobs", [])
        return jobs, data.get("total_count", 0) > 100

    def comparison_run(self, original: dict, run_id: str = "", *, later: bool = False) -> dict:
        def timestamp(run):
            try:
                value = datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
                if value.tzinfo is None:
                    raise ValueError()
                return value
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                raise InvestigationError("comparison_metadata", "GitHub did not return a valid run timestamp.", 502) from exc

        workflow = original.get("workflow_id")
        branch, event = original.get("head_branch"), original.get("event")
        if type(workflow) is not int or not isinstance(branch, str) or not branch or not isinstance(event, str) or not event:
            raise InvestigationError("comparison_metadata", "This run lacks the workflow, branch or event metadata needed for comparison.")
        original_time = timestamp(original)
        if run_id:
            candidate = self.run(run_id)
        else:
            path = (
                f"{self.prefix}/actions/workflows/{workflow}/runs?status=success&per_page=30"
                f"&branch={quote(branch, safe='')}&event={quote(event, safe='')}"
                f"&created={quote('<' + original_time.isoformat(), safe='')}"
            )
            runs = self.api(path).get("workflow_runs", [])
            matches = [
                run for run in runs
                if run.get("status") == "completed" and run.get("conclusion") == "success"
                and run.get("workflow_id") == workflow and run.get("head_branch") == branch
                and run.get("event") == event and timestamp(run) < original_time
            ]
            if not matches:
                raise InvestigationError("comparison_not_found", "No earlier successful run matched within the 30 recent results. Supply an earlier successful run URL for the same workflow, branch and event.")
            candidate = max(matches, key=timestamp)
        if (
            candidate.get("workflow_id") != workflow or candidate.get("head_branch") != branch
            or candidate.get("event") != event or candidate.get("status") != "completed"
            or candidate.get("id") == original.get("id")
        ):
            raise InvestigationError("comparison_mismatch", "Choose a completed, different run of the same workflow, branch and event.")
        if later:
            if timestamp(candidate) <= original_time:
                raise InvestigationError("comparison_order", "The check requires a run created after the original run.")
        elif timestamp(candidate) >= original_time or candidate.get("conclusion") != "success":
            raise InvestigationError("comparison_order", "The baseline must be an earlier successful run.")
        if type(candidate.get("id")) is not int or candidate["id"] < 1:
            raise InvestigationError("comparison_metadata", "GitHub did not return a valid comparison run ID.", 502)
        return candidate

    def root_paths(self, sha: str):
        data = self.api(f"{self.prefix}/git/trees/{sha}")
        return [item["path"] for item in data.get("tree", []) if item.get("type") == "blob"]

    def commit_changes(self, sha: str) -> dict:
        if not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
            raise InvestigationError("invalid_commit", "Commit recovery requires a fixed SHA.")
        data = self.api(f"{self.prefix}/commits/{sha}?per_page=20&page=1")
        if not isinstance(data, dict) or data.get("sha") != sha or not isinstance(data.get("files"), list):
            raise InvestigationError("github_response", "GitHub did not return the requested commit changes.", 502)
        return {
            "sha": sha, "message": (data.get("commit", {}).get("message") or "")[:500],
            "scope": "First page of up to 20 commit files, not necessarily the complete pull-request diff. Changed files do not establish the failure cause. Patches may be absent or excerpted.",
            "files_may_be_incomplete": len(data["files"]) >= 20,
            "files": [
                {**{key: item.get(key) for key in ("filename", "status", "additions", "deletions")},
                 "patch_excerpt": (item.get("patch") or "")[:1500] if index < 3 else ""}
                for index, item in enumerate(data["files"][:20])
            ],
        }

    def check_report(self, job: dict, sha: str, suite_id: int) -> dict:
        match = re.fullmatch(
            re.escape(API + self.prefix) + r"/check-runs/([1-9][0-9]{0,19})",
            job.get("check_run_url") or "",
        )
        if not match or type(suite_id) is not int or suite_id < 1:
            raise InvestigationError("check_unavailable", "This job lacks an exact check-run link or workflow check-suite identity.")
        path = f"{self.prefix}/check-runs/{match[1]}"
        data = self.api(path)
        if (
            not isinstance(data, dict) or data.get("id") != int(match[1])
            or data.get("head_sha") != sha or (data.get("check_suite") or {}).get("id") != suite_id
        ):
            raise InvestigationError("check_mismatch", "The check did not match this job's workflow suite and fixed commit; its output was not used.")
        output = data.get("output") or {}
        count = output.get("annotations_count", 0)
        if type(count) is not int or count < 0:
            raise InvestigationError("github_response", "GitHub returned an invalid annotation count.", 502)
        annotations = self.api(f"{path}/annotations?per_page=20&page=1") if count else []
        if not isinstance(annotations, list):
            raise InvestigationError("github_response", "GitHub returned invalid check annotations.", 502)
        return {
            "check_id": data["id"], "head_sha": sha, "conclusion": data.get("conclusion"),
            "title": (output.get("title") or "")[:250],
            "summary": (output.get("summary") or "")[:3000], "text": (output.get("text") or "")[:3000],
            "annotations_count": count, "annotations_may_be_incomplete": count > len(annotations[:20]),
            "annotation_scope": "Up to 20 retained annotations from this exact job-linked check. No annotations does not mean no failure. An exit code alone does not identify a cause.",
            "annotations": [
                {**{key: item.get(key) for key in ("path", "start_line", "end_line", "annotation_level")},
                 "title": (item.get("title") or "")[:250], "message": (item.get("message") or "")[:1000]}
                for item in annotations[:20]
            ],
        }

    def file(self, path: str, sha: str) -> str:
        if (
            len(path) > 200 or not re.fullmatch(r"[A-Za-z0-9_./@-]+", path)
            or any(p in {"", ".", ".."} for p in path.split("/"))
        ):
            raise InvestigationError("invalid_path", "Tool requested an invalid repository path.")
        data = self.api(f"{self.prefix}/contents/{quote(path, safe='/')}?ref={sha}")
        if not isinstance(data, dict) or data.get("type") != "file" or data.get("encoding") != "base64":
            raise InvestigationError("unsupported_file", "Only regular text files can be inspected.")
        if data.get("size", MAX_FILE_BYTES + 1) > MAX_FILE_BYTES:
            raise InvestigationError("content_too_large", "Repository file exceeds 48 KB.")
        try:
            content = base64.b64decode(data["content"], validate=False)
            if len(content) > MAX_FILE_BYTES or b"\0" in content:
                raise ValueError("not a bounded text file")
            return self.sanitize(content.decode("utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise InvestigationError("unsupported_file", "Repository file is not supported UTF-8 text.") from exc

    def log(self, job_id: int) -> str:
        self.check_deadline()
        if not self.public:
            raise InvestigationError("private_repository", "Repository must be confirmed public first.", 403)
        url = f"{API}{self.prefix}/actions/jobs/{job_id}/logs"
        # Never forward authorization or a signed redirect location to the model/browser.
        deadline = time.monotonic() + 30
        with self.client.stream("GET", url, headers=self.headers) as response:
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location", "")
            elif response.status_code == 200:
                data = bytearray()
                for chunk in response.iter_bytes(chunk_size=16_384):
                    self.check_deadline()
                    if time.monotonic() > deadline:
                        raise InvestigationError("github_timeout", "GitHub log download exceeded the 30-second budget.", 504)
                    data.extend(chunk)
                    if len(data) > MAX_LOG_BYTES:
                        raise InvestigationError("content_too_large", "Job log exceeds 512 KB.")
                return self.sanitize(data.decode("utf-8", errors="replace"))
            else:
                status = response.status_code
                if status == 410:
                    code, reason = "logs_gone", "GitHub no longer provides these logs; they may have expired or been deleted. Retrying or changing a token will not restore removed logs. Try a newer failed run."
                elif status == 401:
                    code, reason = "logs_authentication", "GitHub rejected authentication for this log request. The app operator should check the server-side GitHub credential."
                elif status == 403:
                    code, reason = "logs_forbidden", "GitHub refused access to these logs. Permissions, rate limits or access policies may be responsible; check the job page and ask the app operator to check access."
                elif status == 404:
                    code, reason = "logs_not_found", "GitHub could not find or expose these logs. They may be missing or inaccessible; this response alone does not establish expiration or a token problem."
                else:
                    code, reason = "logs_unavailable", "GitHub could not provide these logs. Check the job page for availability; a temporary GitHub problem may be responsible."
                raise InvestigationError(code, f"{reason} (GitHub HTTP {status}.)", 502)
        if not trusted_log_url(location):
            raise InvestigationError("unsafe_redirect", "GitHub returned an unsupported log download host.", 502)
        return self.sanitize(self._read(location, MAX_LOG_BYTES, {"Accept": "text/plain"}).decode("utf-8", errors="replace"))
