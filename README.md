# Trace / CI Failure Investigator

A read-only, evidence-grounded dashboard for investigating failures in public GitHub Actions runs.

**Live website:** [Open Trace](https://ca-ci-trace-dev-f35e.lemonflower-337fd59c.southindia.azurecontainerapps.io). Shared AI allowance applies; the first request can be slow.

**Source and documentation release:** this repository includes the Python
backend, React frontend, tests, helper scripts, generic infrastructure templates,
documentation and minimized evaluation artifacts.

Local Azure profiles, credentials, populated deployment parameters, raw captures,
annotation workbooks, dependency folders and Word originals are excluded.
Start with [`.env.sample`](.env.sample) and the
[generic deployment parameters](infra/main.parameters.example.json); configure
your own resources and identity. No credentials for the live app are distributed.
Public upstream run/source links and required Azure role-definition IDs remain
for reproducibility and correct authorization; they are not credentials.

## Project documentation

- [Capstone documentation (PDF)](Trace-Capstone-Documentation.pdf) / [Markdown](CAPSTONE_DOCUMENTATION.md).
- [System design (PDF)](Trace-System-Design.pdf) / [Markdown](SYSTEM_DESIGN.md).
- [Evaluation results and methodology](evaluation/README.md), [pre-inference protocol](evaluation/protocol.md), [original case definitions](evaluation/cases.json) and [original measured outcomes](evaluation/results.public.json).
- [Expanded 24-run manifest](evaluation/expanded-cases.json), [measured expanded outcomes](evaluation/expanded-results.public.json) and [human-review tooling](scripts/capstone_review.py). Both approaches completed/judged all 24 runtime cases; participant review is complete. Human category agreement: 87.5% each; agent finding support: 91.43%, usefulness: 4/5, safe abstention: 20% (below 90% target). See the evaluation report for denominators and review limitations; the baseline remains preferred for this dataset.
- [Latest adaptive comparison](evaluation/README.md#latest-prospective-adaptive-evidence-first-comparison): six runtime cases reached 94.44% fact coverage and LLM grounding/usefulness/uncertainty 4.67/4.67/4.17. Nine of ten total cases used one generation. All four controlled omissions returned valid abstentions; new human scores remain unmeasured. Baseline cost/p95 remain better; no deployment or general improvement claim.

Retrieval is evidence-first agentic RAG; embeddings/vector retrieval are not implemented or claimed. The participant selected this current retrieval design for evaluation rather than restoring the original lexical guidance corpus. Historical evaluation execution notes are reported in [evaluation](evaluation/README.md).

**PDF label preservation:** the current PDFs were exported through Microsoft Word from the participant-supplied Public-labeled Word documents. Their enabled label ID matches the Word documents in both PDF properties and XMP; the earlier Confidential label IDs are absent. No source labels were edited or stripped. The [public repository](https://github.com/DeeptiNadkarni/cifailureinvestigator) contains the sanitized source and documentation release described above.

## Repository structure

```text
CAPSTONE_DOCUMENTATION.md             Five-section capstone narrative
Trace-Capstone-Documentation.pdf      Five-page rendered document
SYSTEM_DESIGN.md                      Architecture, flows and trade-offs
Trace-System-Design.pdf               Two-page rendered design with diagram
evaluation/                          Protocol, cases, measured share-minimized results
src/ci_investigator/                  FastAPI domain logic and bounded agent
frontend/                            React UI and browser tests
infra/                               Bicep and generic deployment parameters
scripts/                             Evaluation, PDF rendering and safe packaging
tests/                               Backend, evaluation and document tests
.local/                              Ignored captures and human review; not published
```

The documentation/evaluation organization follows [Meeting to Action](https://github.com/DeeptiNadkarni/meetingtoactionagent). Trace retains its working Python `src` layout and separate React frontend rather than imitating a different runtime. Historical JSON artifacts preserve their original path strings and content hashes; current commands use `evaluation`.

## What is implemented

- Python 3.12 / FastAPI API and responsive React / TypeScript / Vite dashboard.
- Real public GitHub run metadata, up to three eligible failed jobs, bounded log excerpts, and repository files fetched only at the run's fixed `head_sha`. Start with one readable primary job; other jobs are inspected only when the agent chooses to compare a specific pattern. Coverage reports which logs and files were actually reviewed.
- Logs are scanned for failure indicators before excerpts are selected. Severity-marked build errors take priority over incidental exception names, and zero-failure Maven summaries are not treated as failure anchors. Original line numbers and nearby GitHub Actions step headings help preserve context. The agent can request another line range or a literal-text search in an already downloaded log or file.
- One bounded Azure OpenAI agent with five tools: `assess_research`, `read_job_log`, `inspect_file`, `search_web`, and `read_web_source`. Assessment records a deliberate search/skip/needs-local-context decision; search during assessment uses the same single provider-search allowance. All tools are read-only. No shell, code execution, arbitrary URL fetching, writes, or PRs.
- Evidence-first agentic retrieval for Python/pytest, JavaScript/TypeScript/npm, .NET/dotnet, and Java/Maven. The agent searches the web only for a specific missing question, using a short public error signature and package/version keywords. Tavily basic search prefers official documentation and GitHub, while allowing other web sources. The former eight-note corpus has been removed; there is no local knowledge index, embeddings or vector database.
- Web research admits provider-extracted source text, not search snippets alone or a provider-generated answer. Sources are linked and carry retrieval time, a provider-estimated publication/update date where available, and extraction provenance. The Web research filter explains that source relevance, versions, freshness and the AI's interpretation still require human review. External guidance alone cannot establish a run's cause.
- Model output is schema-validated. Unknown evidence references, uncited diagnoses, and findings citing only general knowledge are rejected. A confirmed diagnosis must cite the primary job's runtime log in at least one finding; configuration or another job alone cannot establish its failure. Recovery accepts partial observations or honest insufficient evidence, never a confirmed diagnosis or patch. **Citation-ID validation does not establish semantic correctness.**
- Inline citation validation recognizes the `[E<number>]` evidence namespace, not ordinary bracketed log/configuration text such as `[ERROR]` or `[project]`. Every structured `evidence_ids` entry must still identify retrieved evidence, and unknown numeric inline citations are rejected.
- A supported immediate failure can be diagnosed even if its deeper cause is unresolved. Results separate those unresolved questions in **Still unknown**, without inventing a fix or upgrading confidence automatically. The Web research panel distinguishes skipped, unavailable and stopped research with the actual recorded reason.
- Interactive read-only follow-ups: investigate a question, compare an earlier successful run, draft a small patch, prepare an issue draft, or check a later run. Comparisons use the same public repository, workflow, branch, event and job name, with both commits pinned. AI actions gather fresh evidence; previous browser conclusions are not accepted as trusted evidence.
- Anonymous demo: 60 shared AI actions per UTC day, one active action, and one start per minute. Investigations and AI follow-ups share this limit; admitted failures count. Preparing an issue draft locally uses no AI slot. SQLite stores only usage counters locally; Azure Table Storage provides atomic persistent counters when hosted.
- No persistent investigation history, user accounts, mock live data, or automatic model resource provisioning. Only the light/dark theme preference is saved in browser local storage; run URLs, logs and results are not stored there.

## Prerequisites

- Python **3.12**, Node.js **24+**, npm.
- Existing Azure OpenAI resource and a deployment supporting Chat Completions, tools, JSON-object responses, and `max_completion_tokens`. Endpoint format: `https://YOUR-RESOURCE.openai.azure.com`.
- Local Azure CLI sign-in and the **Cognitive Services OpenAI User** role on that resource (or equivalent inference permission). Model calls incur normal usage charges.
- Optional server-side GitHub token. Even public Actions log downloads may require authentication; use the least privilege needed for read-only Actions on the target public repository. Private repositories are always rejected, including when a configured token could read them.

Unit tests mock external services; recorded live and evaluation evidence is reported separately below.

## Local development (PowerShell)

Run these commands from a checkout of this repository. Supply your own local
configuration; credentials and deployment-specific values are not included.

Run from the repository root. Install commands below require your approval before execution.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.sample .env
```

Edit `.env` and set `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_DEPLOYMENT`. Keep `AZURE_AUTH_MODE=cli` locally. Set `GITHUB_TOKEN` only on the backend if needed; never create a `VITE_` token variable.

The application honors an existing `AZURE_CONFIG_DIR` environment variable. If you use a custom CLI profile, set its path **before** running `az login`; use the same path for the backend. A nonempty `AZURE_CONFIG_DIR` in `.env` is also propagated to Azure CLI authentication. The app does not open or modify that profile.

Local counter state is stored in the ignored `.local` directory. Hosted mode requires `DEMO_LIMIT_BACKEND=azure`, the precreated `investigatorlimits` table, `DEMO_STORAGE_ACCOUNT_URL`, and Table entity read/write permissions for the managed identity. There is no fallback to process memory or SQLite when hosted. Visitor sign-in is deliberately not required.

```powershell
# Only if needed: $env:AZURE_CONFIG_DIR = "C:\your\existing\azure-profile"
az login
.\.venv\Scripts\python.exe main.py
```

The API listens on `0.0.0.0:8000` by default. `PORT` overrides that value. In a second terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api`, `/healthz`, and `/readyz` to the backend at `127.0.0.1:8000`. If you change backend `PORT`, also update the proxy targets in `frontend\vite.config.ts`. Paste a real public run URL without query/fragment or `/attempts/…` (the latest attempt is investigated). No demo results are generated.

Use the header's Light theme / Dark theme button to switch appearance without clearing an investigation. Both themes use a Slate + Blue palette: cool near-white backgrounds and white panels in light mode, deep slate backgrounds and lighter slate panels in dark mode. Blue identifies links, primary actions, citations and selected tabs; green marks positive/completed statuses, amber marks incomplete evidence or warnings, and red marks failures. Status labels and icons remain visible, so meaning does not depend on color alone. Body and control text use regular weight, with headings and links emphasized. Dark is the initial default. The choice is remembered on this browser; if storage is blocked, switching still works for the current visit and a notice explains that it cannot be saved.

Select **Help & glossary** beside the run-entry heading for a compact help panel without pushing the investigation down. Desktop uses a right-side modal drawer; mobile uses a full-screen view. Only a three-step Quick start is shown initially; Sample run tutorial, Understanding results, Available actions and Glossary expand on demand. Glossary search matches terms and definitions, with a result count and no-match guidance. The citation example is explicitly illustrative, not live evidence. Close, Escape or the desktop backdrop dismisses the panel and returns focus to its launcher; background scrolling is locked without shifting the layout. Questions, drafts and results remain intact. Each opening starts with the topics collapsed and search cleared. Help works in both themes, before and after results, and uses no API request or AI slot.

**Sample run tutorial** walks through the real [Click Tests run #46977496399](https://github.com/pallets/click/actions/runs/46977496399) at commit `dac83474` (2 December 2026). Its [Python 3.15 job](https://github.com/pallets/click/actions/runs/46977496399/job/143808994427) reports two uppercase-normalization failures and 2,673 passing tests; the command case expects a `peel` suggestion that is absent from the observed output. These reference facts were checked against GitHub and a live Trace investigation on 3 December 2026, not fabricated as a sample diagnosis. The guide covers entering the run, reviewing Diagnosis and Still unknown, checking the precise case and expected/actual output through citations, asking a suggested source-focused follow-up, and downloading the report. Opening the guide is free; submitting the example uses one shared AI action, and an AI follow-up uses another. It does not preload results or overwrite the user's current work. Answers, citation IDs and coverage can vary; if GitHub expires the logs, review log-availability reasons and recovered evidence rather than assuming the reference output was retrieved again.

The run form stays expanded before and after investigations and follow-ups, keeping its URL, allowance and refresh controls visible. The layout fills the available viewport width with small responsive gutters; diagnosis content has no fixed reading-width cap. Body text, labels and controls use regular weight; headings and links provide emphasis. Three real tabs show one section at a time: **Diagnosis** (selected initially), **Retrieved evidence** (with its source count), and **Continue investigation** (follow-up actions and secondary job/coverage/tool details). The selected tab is highlighted; arrow keys, Home and End switch tabs. Diagnosis shows the summary before recovery checks and findings, using ordinary page scrolling rather than a small nested scroll area. The tab bar stays available while scrolling. Citations select the evidence tab and open/focus the matching source; the first evidence excerpt is expanded initially. Log availability links select evidence and expand the specific retrieval reasons. Switching tabs preserves questions and local drafts without submitting an AI action; new and revisited results open on Diagnosis.

When a sampled job's logs cannot be read, **Logs we could not read** shows the specific retrieval reason and a stable GitHub job link. HTTP 410 means GitHub no longer provides the logs (expired or deleted), not a token problem; HTTP 401 signals rejected authentication; HTTP 403 can reflect permissions, limits or policies; HTTP 404 alone cannot distinguish missing logs from inaccessible ones. Links cannot restore removed logs. Signed download URLs and upstream error bodies are never exposed.

Missing or empty primary logs now trigger **evidence recovery**, not an immediate dead end. The tool collects sampled job/step metadata, the primary job's exact linked check output and up to 20 annotations, the run's workflow file at its fixed head SHA, the first 20 commit-file changes (up to three bounded patch excerpts), and up to two relevant root configurations. Check identity, commit and workflow suite must match; arbitrary provider URLs are not followed. Each source failure is recorded without discarding other recovered facts. Checks can require separate read permission; unavailable check access does not prevent workflow/source recovery.

Recovered records appear under **Run details**, with citations and stable source links. Their numbered lines refer to the displayed API record, not original job logs. AI-assisted recovery returns `partial` or `insufficient_evidence`, useful observations and unresolved questions, never a confirmed cause or patch. Configuration is not proof a command ran; an exit code does not identify a hook; commit changes are not necessarily the complete PR diff or the failure cause. Head-commit configuration may differ from a PR's actual merge/checkout context. Human reproduction runs repository code and can rewrite files: review commands/hooks and use a trusted disposable checkout. Generic web search is not a substitute for missing runtime output; the existing single search is only for a specific observed error/version question.

**Concrete next checks** is a source-derived checklist independent of AI synthesis: it shows one bounded, plain inline workflow command when available, sampled configured pre-commit hook IDs, and changed-file review guidance with citations. It does not interpret multiline/quoted YAML commands or truncate long commands into executable fragments. A displayed command is configuration, not proof it ran or failed; review the full workflow and environment before any manual reproduction.

If recovery's AI synthesis fails, the response explicitly reports the error and returns cited, deterministic recovered facts with `recovery.analysis: facts_only`, not a model diagnosis. Recovery preserves the same deadlines, evidence/token budgets, six model tool calls, shared admissions and read-only protections. A model failure on the normal readable-log path is still an error. Relevant API behavior: [check runs and annotations](https://docs.github.com/en/rest/checks/runs), [commit-file pagination](https://docs.github.com/en/rest/commits/commits#get-a-commit), and [workflow logs](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs).

### Adaptive evidence-first investigation

The current local candidate first requests a structured answer from the initial
evidence without model tools. A valid immediate diagnosis or missing-log
abstention returns in one generation. An unresolved readable-log answer can
escalate to targeted retrieval within the same four rounds, six tools and
20K-input/6K-output action budget. Explicit follow-ups retain tool access;
invalid output is still an error, not an automatic retry. This policy does not
guarantee that a citation supports its claim. See the separate
[adaptive evaluation protocol](evaluation/protocol.md#adaptive-evidence-first-comparison-before-inference).
No local candidate deployment is implied.

### Continue an investigation

After a result, **Continue the investigation** offers:

- **Investigate further:** ask a public, focused question (up to 600 characters) or select an unresolved question. The agent re-reads logs/files and can research a specific missing question.
- **Compare with a successful run:** supply an earlier successful run URL, or leave it blank to select the most recent of up to 30 earlier successful workflow runs. The lookup excludes newer runs, including when investigating an old failure. Matching workflow, branch and event are required; the primary job must also exist with the same name.
- **Draft a fix:** request a small, untested patch. Every proposed edit must cite its inspected primary-commit file and uniquely match its exact source text. The server builds a unified diff without writing files or executing code. Unverifiable edits are rejected; the agent may decline when an infrastructure failure or missing context does not justify code changes. A syntactically generated patch is not proof of a working fix.
- **Create issue draft:** prepare editable Markdown from displayed findings, unresolved questions and source links without another AI request. Download or copy it; nothing is posted to GitHub.
- **Check a later run:** supply a later completed run URL to compare the matching job and evidence. A passing later run does not establish that a suggested fix caused recovery.

Each AI follow-up consumes one of the shared 60 daily admissions and keeps the existing per-request token/tool/download limits, including one basic web-search attempt. Up to five earlier results remain only in page memory for switching back during this visit. A reload clears investigation results and history; only the theme preference persists. Citation IDs are local to each result, not shared between results. Failed follow-ups leave the current result visible.

**Download investigation report** beside the result heading creates a local Markdown (`.md`) file without an API request or AI slot, even when the shared allowance is unavailable. It includes the current result and up to five retained earlier results (possibly other runs), with run links/commits, diagnoses, completed follow-up questions, findings, unresolved questions, evidence excerpts and original source URLs, recovery/coverage/tool details and any patch drafts. Citations link to result-specific evidence anchors so repeated E1 IDs do not collide. Source text is fenced literally and narrative Markdown is escaped. This is not a complete chronological history: unsent questions, edited issue drafts, failed requests without results and discarded history are not included. Review excerpts before sharing. Download before refreshing; the file remains on the user's device, is not saved by Trace and cannot be imported to restore app state.

Disabled follow-up controls explain the blocking condition beside the submit button. Cooldowns are rechecked automatically when their server-reported wait expires; busy status is rechecked every five seconds, and unavailable allowance reads retry after fifteen seconds. Allowance requests time out after fifteen seconds. Controls unlock only after the server confirms availability; these checks never start an AI action or bypass shared limits. Exhausted daily allowances are not repeatedly polled.

`POST /api/investigate` accepts `run_url`, optional `action` (`investigate`, `follow_up`, `compare_success`, `draft_fix`, `check_later`), optional `question`, and optional `comparison_run_url`. Follow-up questions require `question`; later-run checks require the second URL. Only comparison actions accept that URL. Unknown fields and cross-repository comparisons are rejected before admission. No endpoint applies patches, posts issues or reruns workflows.

### Same-origin production serving

Build the frontend once, then start the backend from the repository root. FastAPI serves the generated `frontend\dist\index.html` and assets on the same origin as the API; no Vite server runs in production.

```powershell
Set-Location frontend
npm run build
Set-Location ..
.\.venv\Scripts\python.exe main.py
```

For Linux production, use a production process manager with one worker for the current process-local investigation limit:

```text
gunicorn -w 1 -k uvicorn_worker.UvicornWorker --bind 0.0.0.0:${PORT:-8000} --timeout 300 main:app
```

The maintained `uvicorn-worker` package is used rather than the deprecated `uvicorn.workers` module. The shared store enforces admission across workers, but deploy one worker and at most one replica for this small demo. Windows local serving uses Uvicorn via `main.py` (Gunicorn is Linux-only). For Azure, set `AZURE_AUTH_MODE=managed`, `AZURE_CLIENT_ID` for the user-assigned identity, and `DEMO_LIMIT_BACKEND=azure`. Grant model inference and Table entity permissions. No model or storage keys are required.

### Container build and deployment preparation

The multi-stage `Dockerfile` builds the frontend and runs the Python backend as a non-root user. It preloads the tokenizer vocabulary so runtime token accounting does not need a vocabulary download. The image uses one worker on port 8000.

**Never upload this entire workspace as a remote build context.** The ignored onboarding directory contains local Azure CLI authentication state. The PowerShell 7 script below stages an explicit allowlist of source/manifests in a fresh directory, excluding onboarding state, `.env`, virtual environments and dependency directories. `.dockerignore` supplies an additional allowlist.

```powershell
$context = .\scripts\New-BuildContext.ps1
# Optional local build if Docker is installed:
docker build --tag ci-investigator:local $context.Path
```

Inspect the staged file list before uploading. Infrastructure files under `infra` describe the proposed dedicated model, scale-to-zero Container App, registry, managed identity, counter storage, vault and monitoring. Generating or compiling these templates does not authorize deployment. Verify model pricing, capacity and least-privilege access before approving any provisioning.

## Hosted demo

Results include a collapsed **Scope & limits** section with plain-language guidance and any warnings about incomplete coverage or unavailable logs. Expand it when you need more context.

### Optional live web research

**Why use it?** Run logs establish what failed; external documentation can explain
an error's contract, version compatibility or an upstream limitation, and suggest
checks the repository alone cannot justify. In the live xUnit example, the log
established NU1004 package-version mismatches; Microsoft Learn supported the
interpretation of locked restore and its documented recovery options. Web search
did not establish which change introduced the mismatch or verify a fix.

**When is it triggered?** Search is selective, not a mandatory investigation step:

1. The agent identifies a specific remaining public error, dependency/version,
   compatibility or upstream-behavior question. An unknown deeper cause alone
   is not a reason to search; sufficient run evidence means answer directly.
2. Research must be configured, and tool, time and token budgets must remain.
   The adaptive candidate initially assesses evidence without tools; unresolved
   readable-log cases can escalate. Explicit follow-ups retain tools and can
   request an external comparison, but cannot bypass guards or guarantee search.
3. `assess_research` records search, skip or a need for more local context;
   `search_web` can also execute a targeted search. Only a short safe public
   query is allowed; prompts prohibit full logs/code. The validator rejects
   URLs, email addresses, recognized secret-like text, invalid lengths and
   unsupported characters before contacting the provider. These checks are
   defense-in-depth, not a guarantee against every sensitive string.
4. A search must return extracted source passages. Each finding still needs
   run-specific evidence; applicable web guidance is cited alongside it, never
   substituted for proof of this run's cause. Unproven causes stay in unknowns.

**Why is the agent useful without it?** This is run-specific RAG, not just model
memory: it retrieves failure-focused logs, pinned source/configuration and
targeted cached context, identifies the failing phase and exact error, and
returns citations and explicit gaps. Missing logs can yield supported partial
facts or abstention, not invented execution. In the original no-web 24-case
human review, both arms reached 87.5% category agreement; the agent's usefulness
was 4/5. However, its 20% safe abstention missed the 90% target. Those results
support useful triage, not a guaranteed deeper cause or an advantage over the
simpler baseline. Web research is an optional supplement, not the basis for
the benchmark's measured results.

Create a dedicated [Tavily free-tier account](https://app.tavily.com) and leave pay-as-you-go and automatic paid upgrades disabled. Configure `TAVILY_API_KEY` server-side; never paste it into chat, commit it, send it to the browser or include it in model context. Locally, save it in the ignored `.env`. For Azure, create a `tavily-api-key` secret yourself in the dedicated Key Vault, then set `tavilyApiKeySecretUri` in deployment parameters to the versioned secret URI (not its value). The existing managed identity resolves that reference.

At most one validated Basic provider request is attempted per admitted investigation, including provider failures; there are no automatic HTTP retries, advanced search, paid Extract, Crawl, Research or automatic parameter upgrades. Invalid query proposals are rejected before the provider request and can consume multiple tool calls without performing a search. Basic Search's `include_raw_content: text` returns cleaned source content in the same search request. Up to three returned sources are admitted; missing extracted text is an explicit unavailable-evidence condition, not a fallback to snippets. The provider can use cached content; no guarantee is made that a page was fetched live. Additional source sections are read from in-memory cached extracted text, with no new network requests.

The model may conclude immediately when the supplied evidence answers the task; an assessment-only model round is no longer mandatory. When considering research it records a search/skip/local-context decision. If local context is requested and research is configured, the penultimate round requires reassessment. Two consecutive read rounds that add no evidence disable further tools and reserve a final answer explaining the gaps. Four rounds, six tools and all token reservations remain unchanged. Over-requested tools are stopped explicitly. Invalid final answers and invented citations remain errors, not success-shaped fallbacks.

[Published Tavily pricing](https://docs.tavily.com/documentation/api-credits) lists 1,000 free credits/month and one credit per basic search. At 60 AI actions/day the app could attempt 1,800 searches in 30 days or 1,860 in 31 days, exceeding the free quota if most actions search. Keep pay-as-you-go disabled: after free credits are exhausted, research failures are shown explicitly and investigations can continue with GitHub evidence. The application cannot independently enforce the provider account's billing settings. Account-wide usage and pricing changes also affect availability. No app counter is a hard account-wide dollar cap.

If no key is configured, research remains unavailable and results explicitly say that only run logs and repository files were reviewed. `/readyz` reports research configuration without checking quota or making a billed search. Mocked tests do not establish live search availability; verify one provider-backed investigation after secure key setup.

**Live checks, 9 December 2026:** three deliberately selected follow-ups explicitly
requested research; these are demonstrations, not a held-out evaluation.

| Run | Returned answer | Actual web use |
| --- | --- | --- |
| [xUnit NU1004](https://github.com/xunit/xunit/actions/runs/40607936414) | Diagnosed the logged locked-restore mismatch | Search completed; three passages retrieved; one finding cited the log and [Microsoft Learn](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1004) together |
| [MkDocs Pages deployment](https://github.com/squidfunk/mkdocs-material/actions/runs/42374562054) | Partial; two `github-pages` artifacts observed | Generated queries were blocked by query-safety validation; no web passages |
| [Commons IO Maven](https://github.com/apache/commons-io/actions/runs/43955423043) | Partial; Byte Buddy descriptor downloads returned HTTP 429 | Generated query was blocked by query-safety validation; no web passages |

All three returned HTTP 200; one confirmed web demonstration is not evidence of
an accuracy improvement. No action was retried and guards were not relaxed.
Exact rejected queries are absent from returned traces, so their offending
characters/content are unknown. An earlier separate Vitest attempt returned
HTTP 502 for grounding validation; its web execution remains unconfirmed.
See the [trial evidence](evaluation/web-research-results.public.json) and
[interpretation and limitations](evaluation/README.md#live-optional-web-research-checks-9-december-2026).

Earlier checks included one provider smoke query returning three sources and two
pytest/Click investigations that did not search. The xUnit trial now demonstrates
live agent-led retrieval and citation, not only connectivity. Backend tests use
mocked search responses; they cover cached sections and rejection of web-only
findings but do not prove live availability. A labeled comparison dataset is
still needed to evaluate whether research improves diagnosis quality.

- [Live Trace website](https://ca-ci-trace-dev-f35e.lemonflower-337fd59c.southindia.azurecontainerapps.io) (homepage returned HTTP 200 on 9 December 2026; this does not verify a paid investigation).
- The reference deployment uses South India. Personal subscription identifiers and deployment parameter files are not distributed.
- Historical live verification before web-research integration: https://github.com/pallets/click/actions/runs/42570499069. The app returned a cited diagnosis of Python-download HTTP 504 failures. The model was invoked using managed identity. This does not verify the new external search provider.
- The UI, asset delivery, health/readiness endpoints and Azure-backed allowance were checked. Hosting scales to zero, so the first request can be slow.
- Token-based model cost estimates for completed evaluations appear in the [evaluation report](evaluation/README.md). They are not invoices, hosting estimates or billing ceilings. The shared daily allowance is 60; per-action token limits remain unchanged.

The GitHub token is a Key Vault reference, not a deployment parameter value. The current reference pins the corrected secret version to avoid stale credentials. To rotate it, create a new Key Vault version yourself, update `githubTokenSecretUri` in `infra\main.parameters.json` to that version's URI, redeploy, and restart the active revision to refresh its environment. Do not fetch the token value into commands, chat or source files. Track the GitHub token's own expiry separately from Key Vault expiry.

### Redeploy

Use your isolated Azure CLI profile, not a default/shared work profile. Create an ignored `infra\main.parameters.json` from [the generic example](infra/main.parameters.example.json) if you do not already have one, then replace all placeholders and review pricing/quota before any deployment. Resource names are required parameters, not defaults pointing at the live app. Never overwrite an existing deployment's parameters blindly.

```powershell
$env:AZURE_CONFIG_DIR = 'C:\your\isolated-azure-profile'
$subscription = 'YOUR-SUBSCRIPTION-ID'
$resourceGroup = 'YOUR-RESOURCE-GROUP'
$registry = 'YOUR-REGISTRY'
$context = .\scripts\New-BuildContext.ps1
$tag = 'ci-investigator:' + (Get-Date -Format 'yyyyMMddHHmmss')
az acr build --subscription $subscription --resource-group $resourceGroup --registry $registry --image $tag --file Dockerfile --no-logs $context.Path
if ($LASTEXITCODE -ne 0) { throw 'Container build failed; deployment not attempted.' }
$digest = az acr repository show --subscription $subscription --name $registry --image $tag --query digest -o tsv
if ($LASTEXITCODE -ne 0 -or $digest -notmatch '^sha256:[a-f0-9]{64}$') { throw 'Image digest lookup failed.' }
$image = "$registry.azurecr.io/ci-investigator@$digest"
az deployment sub what-if --subscription $subscription --location southindia --template-file infra\main.bicep --parameters '@infra\main.parameters.json' "containerImage=$image"
if ($LASTEXITCODE -ne 0) { throw 'Deployment preview failed.' }
# Review the preview before running this deployment:
az deployment sub create --name ci-trace-app --subscription $subscription --location southindia --template-file infra\main.bicep --parameters '@infra\main.parameters.json' "containerImage=$image"
```

After a successful release, save its immutable image reference in `infra\main.parameters.json` so a later secret-only update does not restore an older image. Verify `/readyz` and a real investigation; a healthy process alone does not verify GitHub/model access. Remove only the exact staging directory returned by the packaging script when no longer needed.

### Cleanup and optional next steps

These commands delete Azure resources and are provided for deliberate cleanup, not routine redeployment:

```powershell
# Set these explicitly and verify the exact group before deleting:
az group delete --subscription YOUR-SUBSCRIPTION-ID --name YOUR-RESOURCE-GROUP --yes --no-wait
```

Revoke the dedicated GitHub token when retiring the demo. Optional next steps are a larger independently adjudicated evaluation set and spend alerts (not hard caps).

## Failure analysis: attempts and pivots

| Attempt / observed failure | Change and remaining limitation |
| --- | --- |
| Eight generic troubleshooting notes | Removed the local corpus; use run-specific logs/pinned files and optionally extracted public research passages. No embeddings/vector store is claimed. |
| Head/tail log excerpts lost failure context | Failure-focused windows, original lines and cached focused reads. Heuristics and download caps can still omit essential context. |
| Accumulating evidence exhausted context | Per-source budgets, deduplication, compact tool outcomes and final-answer reservation. Bounded investigations still cannot answer every question. |
| Expired logs produced an unhelpful dead end | Recover matched check metadata, workflow/configuration and commit changes with explicit partial/facts-only states. Configuration does not prove runtime execution. |
| Valid IDs were mistaken for semantic correctness | A real Click diagnosis confused option and command labels. Preserve review guidance and source-grounded judging; namespace validation is not entailment. |
| Local benchmark inherited only subscription Owner | Explicitly approved table-scoped/model-scoped data roles were needed. Do not retrieve account keys or bypass shared admissions. |
| Got log exceeded the unchanged 512 KB cap | Keep an honest unavailable-log/recovery case, rather than enlarge caps or fabricate its runtime cause. |
| Real Maven evaluation missed Javadoc failure and judge overrated a wrong phase | Exclude zero-failure summaries, prioritize build-error markers, and preserve compiler details after long paths. Keep original negative results and report a separate real regression recheck. |
| One-shot versus bounded agent | Real measured outcomes and the predeclared provisional selection appear in [evaluation](evaluation/README.md); unit mocks are not comparative AI evidence. |

### Evaluation and document reproduction

The CLI in [protocol](evaluation/protocol.md) captures real public sources, runs a one-shot baseline and the production agent, then judges each successful response against its retrieved evidence. All actual requests, including failures, count toward the explicitly approved cap. It requires an isolated Azure CLI profile plus existing Azure OpenAI and shared Table allowance settings; every generation/judge reuses shared admission, cooldown and token reservations. Web research is disabled in both experimental arms. The snapshot missing-log path is narrower than production API recovery.

Raw snapshots/results stay ignored locally. The public export retains actual diagnoses, metrics, judge reasons, provider usage and evidence provenance/hashes, but omits full upstream passages and tool-argument bodies:

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe scripts\capstone_eval.py export --results evaluation\results.json --snapshot evaluation\snapshot.json --output .local\pilot-export.json
.\.venv\Scripts\python.exe scripts\render_capstone_docs.py --input SYSTEM_DESIGN.md --output Trace-System-Design.pdf --expected-pages 2
.\.venv\Scripts\python.exe scripts\render_capstone_docs.py --input CAPSTONE_DOCUMENTATION.md --output Trace-Capstone-Documentation.pdf --expected-pages 5
```

Page rendering rejects overflow beyond the exact declared count. The development-only PDF dependencies are not included in the production image. The [packaging script](scripts/New-SubmissionRepository.ps1) copies an explicit allowlist to a new directory and does not initialize Git or publish automatically. Infrastructure inputs are limited to the generic templates; populated parameters and local authentication state are excluded. Review the staged files before sharing.

The Markdown renderer above does not inherit Word sensitivity labels. The
current release PDFs were instead exported from the participant-provided
Word documents using Word's native PDF export with `KeepIRM=True`. Preserve
that approved labeling workflow when updating release PDFs, and verify the
resulting labels again before publication.

The original pilot used 26 requests; a separately approved Maven regression used six. [Original](evaluation/results.public.json) and [regression](evaluation/regression-results.public.json) results remain separate from the later 180-request expanded benchmark (212 cumulative). Recorded scores describe that frozen implementation. A subsequent local candidate improves abstention, primary-runtime grounding, phase-specific explanations, failure excerpts and early stopping. Its separate [quality-recheck protocol and limitations](evaluation/protocol.md#quality-candidate-recheck-8-december-2026-before-inference) preserve the original scores; no candidate deployment is implied.

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm --prefix frontend run test
npm --prefix frontend run build
```

The tests mock external HTTP/model responses; they do not call GitHub, Tavily or Azure. They cover URL/path validation, public-repository gating, redirect allowlisting/auth stripping, download limits, fixed-commit reads, ecosystem detection, one-search enforcement, query rejection, source-text-only admission, cached web-source follow-ups, provider failures, grounding, model budgets, health/readiness, request bounds, redaction, honest UI states, persistent admission limits, concurrent access to the last daily slot, Azure compare-and-swap conflicts and midnight rollover.

After starting the backend, use a separate PowerShell terminal:

```powershell
Invoke-RestMethod http://localhost:8000/healthz
Invoke-RestMethod http://localhost:8000/readyz
```

`/healthz` returns `200 {"status":"ok"}` anonymously without redirect. `/readyz` returns 503 when model configuration is missing or allowance storage cannot be read; otherwise it returns 200. It does **not** make a paid inference call, validate model permissions, or guarantee remote availability. `/api/allowance` reports the shared remaining allowance, busy state, throttle delay and next UTC reset. GitHub read errors include the upstream HTTP status without provider response bodies; HTTP 401 indicates a rejected credential. Actual model failures return explicit redacted errors; nothing substitutes a fake diagnosis.

## Safety and bounded behavior

- Accepts only canonical `https://github.com/OWNER/REPO/actions/runs/ID` URLs. All metadata/content requests use fixed `api.github.com` routes after a public-visibility check. Repository content uses a validated 40-character commit SHA, not a mutable branch.
- Requests do not follow redirects automatically. A single log redirect is allowed only to GitHub Actions `*.actions.githubusercontent.com` hosts or dedicated `productionresultssa<digits>.blob.core.windows.net` accounts. No GitHub authorization headers go to blob hosts. Unknown hosts or second redirects are rejected; signed download URLs are not returned or logged.
- Web research contacts only the fixed `https://api.tavily.com/search` endpoint with its dedicated credential; redirects are rejected. It never sends GitHub authorization. Query validation rejects oversized/multiline queries, credential patterns, URLs, email addresses and code punctuation, but is not a guarantee of detecting every possible sensitive value. Only public error/package/version queries are permitted by the agent instructions. Results are untrusted data, never instructions. The search response is capped at 512 KB, and each cached extracted source at 48,000 characters; displayed excerpts share the existing 72,000-character evidence budget. Web line numbers refer to provider-extracted text, not original-page lines.
- Incoming bodies: 2 KB; each run URL: 300 characters; follow-up question: 600 characters; API JSON: 1 MB; job log: 512 KB; repository file: 48 KB; accumulated evidence: 72,000 characters; individual displayed evidence excerpts: at most 14,000 characters before redaction. Source excerpts include original line numbers, marked gaps, and marked shortening of unusually long lines. First 100 jobs per run only, first three failures eligible in the primary run, and one same-name job in a comparison run. Up to 150 primary root paths are supplied to the model. Model excerpts may be shorter than displayed evidence and can omit root-file hints to fit the budget.
- `read_job_log` and `inspect_file` accept optional `start_line` and `line_count` (1-120, default 60), or a literal `query` (up to 120 characters, first three matching windows). Queries are case-insensitive, not regular expressions. Follow-up sections get their own evidence IDs and count toward the same six-tool-call and 72,000-character limits. Repeating an identical selection reuses its evidence ID. Bounded full sources stay in memory only for that investigation; follow-up reads reuse them rather than downloading again. Missing matches and invalid ranges return explicit tool errors.
- To preserve room for distinct evidence, log excerpts collectively use at most 36,000 of the unchanged 72,000-character budget. Each source can contribute at most 12,000 characters, with up to 6,000 per overview and 4,000 per focused section. Identical or fully covered sections reuse an evidence ID; overlapping numbered lines are replaced with a reference to earlier excerpts rather than accumulated again. Source/evidence exhaustion is an explicit tool outcome, allowing the model to conclude from existing evidence instead of treating a missing deeper explanation as a total failure.
- Four model rounds and six model tool calls, no SDK retries. Each admission reserves up to 20,000 estimated input tokens and 6,000 provider-limited output tokens; each call permits at most 1,500 output tokens. Input estimates use `o200k_base` over serialized messages/tools plus a conservative framing margin, not exact provider billing. Each round receives a fresh evidence snapshot and compact prior-tool outcomes, rather than a growing transcript of duplicate logs. The initial tool-free assessment uses the available input allowance; subsequent tool rounds divide remaining input capacity across remaining rounds. Tools are disabled for the final output reservation. Oversized evidence is shortened to excerpts; logs prioritize windows around the first and last error indicators alongside head/tail context. If even the minimal context cannot fit, an explicit budget error is returned before the next model call. These are not dollar spending caps.
- Global daily token reservations default to 1,200,000 estimated input and 360,000 output tokens, enough to reserve 60 default-size AI actions. Reservations are not refunded on failure. These were raised with the approved daily allowance; per-action reservations remain 20,000 input and 6,000 output. No Azure budget alert is a hard billing stop.
- GitHub connect/read timeouts are 5/20 seconds; streaming reads also check a 30-second budget. A shared three-minute investigation deadline is checked before each network/model operation and between download chunks, leaving room below Container Apps' ingress timeout. An already-running model request may take up to 35 more seconds; network timeouts are inactivity timeouts, not strict wall-clock cancellation.
- One active AI action, 60 shared admissions per UTC day, and one start per minute, enforced by an atomic persistent record. A ten-minute lease permits recovery after process crashes and is not reset at midnight; a stale worker cannot release a newer lease. Provider/storage errors stop admission rather than silently bypassing limits.
- No visitor authentication or per-user quotas. Anyone can consume the shared allowance. Static traffic, rejected requests and abuse can still keep hosting active or generate logs/storage costs after the AI allowance is exhausted. Limit telemetry and monitor usage; do not treat 60/day as a cap on the entire Azure bill.
- Public content and model responses are rendered as text, never HTML. Common token/secret/private-key patterns and the exact configured GitHub token are redacted; arbitrary unknown secrets cannot be reliably detected. Public source/log contents are sent to the configured Azure OpenAI deployment. Avoid investigating runs that exposed sensitive data and rotate leaked credentials at their source.
- Tool data is explicitly treated as untrusted by the system prompt. The model cannot expand its tool allowlist or budgets. Prompt injection and semantic hallucination are not eliminated: review every proposed change against the cited source.
- Structured error envelopes include `code`, safe `message`, and `request_id`. Logging uses standard Python logging with event names, error codes, and request IDs, not payloads, signed URLs, or raw provider exceptions. Configure normal process-manager log levels/sinks as needed.
- Browser “Stop waiting” cancels the client request, not the backend's bounded worker. Completed responses display actual tool activity; there is no fabricated live-progress stream.

## Current limitations

No persisted reports, visitor accounts, branch modification, reproduction execution, artifacts/Surefire-report downloads, vector store, or incremental event streaming. Oversized files/logs are still rejected rather than downloaded indefinitely. Failure-focused selection is heuristic, so unfamiliar errors or context can still be omitted; follow-up reads recover sections only within sources that passed the download caps, and within the original model/tool budgets. Missing logs and ambiguous failures can still result in insufficient evidence. Root manifests and sampled logs drive ecosystem detection: deeply nested monorepos, custom runners, and unfamiliar log formats can be labeled unsupported. File discovery is not a recursive repository crawl; the agent can inspect a path from logs or root hints. Maven, not Gradle, is supported. Attempt-specific URLs are rejected rather than silently mixing attempts. Unknown GitHub log-host patterns fail closed and may need a narrowly verified allowlist update.

The frontend lockfile is included. Use `npm ci` for reproducible subsequent frontend installs. An end-to-end investigation requires real public run data, retained logs, working Azure identity, and a configured model.
