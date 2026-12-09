# Trace / CI Failure Investigator
## Capstone Project Documentation | [Live app](https://ca-ci-trace-dev-f35e.lemonflower-337fd59c.southindia.azurecontainerapps.io)
**Purpose:** Turn one failed public GitHub Actions run into an evidence-grounded explanation, concrete next checks and explicit unknowns.
**Technology:** Python 3.12, FastAPI, React/TypeScript, Azure OpenAI, Pydantic, Azure Container Apps and Azure Table Storage.

## 1. Project Overview
### Problem statement
CI failures scatter useful context across job logs, workflow configuration and repository files. A developer must distinguish the actual failing check from routine errors, downstream cleanup noise or plausible but unsupported causes. Generic advice can sound convincing while diagnosing the wrong phase.
Trace addresses a narrow task: investigate one failed public GitHub Actions run and explain its immediate observable failure with citations. It does not autonomously fix code, reproduce a failure or verify a patch.
### Intended users and goals
Developers and maintainers need a faster starting point for triage: the sampled failing job, exact error or expected/actual mismatch, relevant source at the run commit, a useful next step, and an honest boundary around what remains unknown.
The application supports Python/pytest, JavaScript/TypeScript/npm, .NET/dotnet and Java/Maven. It samples at most three failed jobs, starts with one primary job and reports actual coverage. A scoped setup/test/build failure can be useful without proving its deeper cause.
### User experience
A responsive dashboard separates Diagnosis, Retrieved evidence and Continue investigation. Inline citations open the relevant source. Follow-ups collect fresh evidence; matched-run comparisons require the same repository/workflow/branch/event/job context. Suggested patches are untested and unapplied; issue drafts are editable and never posted.
The interface includes light/dark themes, a compact help drawer and a real Click tutorial. Results and up to five earlier results remain only in page memory. Downloadable Markdown reports save current evidence and findings on the user's device without another model call.
### Scope and success criteria
A useful answer identifies an observed failure, cites retrieved evidence, provides human-checkable advice and separates hypotheses from established facts. Private repositories, arbitrary browsing, repository code execution, automatic reruns and verified-fix claims are excluded.
Evaluation compares a one-shot baseline with the bounded agent, using real public failures and explicit insufficient-evidence negatives. Deterministic reference validation, LLM judging and participant review measure different properties; none alone establishes correctness.
<!-- pagebreak -->
## 2. Approach and Data Processing
### Data surface and ingestion
The knowledge base is the selected run's real evidence: run/job metadata, retained logs and repository files at the fixed head SHA. The backend validates a canonical GitHub Actions URL, confirms public visibility, samples failed jobs and enforces bounded reads. It never uses repository credentials to admit a private project.
Production limits include 1 MB API responses, 512 KB logs and 48 KB source files. Known secret patterns are redacted; upstream errors become explicit source-specific notices. Redaction is not proof that every possible secret has been detected.
### Evidence-first retrieval
Failure-focused windows prioritize severity markers and expected/actual output while preserving original line numbers, source links and marked omissions. Cached bounded sources support nearby-line and literal-query retrieval without another download. This recovers context that a head/tail excerpt can miss.
The agent can inspect a pinned file or another eligible job to answer a concrete question. A similar error in another job is not proof that every sampled job shares the same cause. File context is tied to the run SHA, though a pull request's actual merge/checkout context may differ.
### Retrieval design and alternatives
Trace uses run-specific agentic RAG, not vector search: failure-focused logs, pinned files and cached reads ground the error and phase. No web is required: both original no-web arms had 87.5% category agreement. General guidance cannot prove a run's cause.
Optional Tavily research answers a missing public error/version/compatibility question. It needs configuration, budget and a safe query; sufficient evidence means skip. Follow-ups may request it. One Basic search admits three extracted passages at most; no logs/code/secrets in queries. Each finding needs run evidence. Comparisons disable web; demos are separate.
### Missing-evidence recovery
When primary logs are missing or empty, collect exact job-linked check output and annotations, the pinned workflow, bounded commit-file changes and relevant root configurations. Check identity, commit and workflow suite must match.
Recovered facts explain what remains inspectable and how a human could obtain discriminating evidence. A workflow command is configuration, not proof it executed; an exit code does not identify a failing hook; changed files are not proven culprits. If synthesis fails, explicitly labeled facts-only output preserves useful citations without pretending to be a successful AI diagnosis.
### Typed evidence contract
Evidence IDs refer to returned log, file, metadata or web passages. A Diagnosis contains status, summary, cited findings and unknowns. Pydantic and reference checks reject malformed or unknown citations; these checks do not prove that the prose is entailed by the cited text.
<!-- pagebreak -->
## 3. Architecture and Features
```mermaid
flowchart TB
    U["React UI / run and follow-up"]
    A["FastAPI / validated request and admission"]
    G["GitHub / public run at fixed SHA"]
    R["Bounded evidence / cached source windows"]
    M["Azure OpenAI / four-round tool loop"]
    V["Pydantic / citation validation"]
    O["Diagnosis / evidence and local report"]
    U --> A
    A --> G
    G --> R
    R --> M
    M --> V
    V --> O
```
**Figure 1.** Core investigation flow. Atomic Azure Table counters gate each AI action; optional extracted web research feeds the same bounded evidence loop. The [system design](SYSTEM_DESIGN.md) details dependencies and trade-offs.
### Orchestration approaches
The baseline performs one structured generation from initial failed-job evidence without tools. The current adaptive agent first does the same: return a valid diagnosis or missing-log abstention immediately; escalate unresolved readable-log cases to targeted tools. Explicit follow-ups retain log/file reads and optional research. This is one bounded investigator, not a distributed multi-agent system.
Each action permits four model rounds, six tool calls, 20K estimated input and 6K output reservation; output is capped at 1,500 tokens per request. Compact evidence snapshots, source deduplication and a final-answer reservation prevent unlimited context growth.
### Grounding, trust and user control
Tool output is untrusted data, never policy. The model cannot execute commands, write files or browse arbitrary URLs. A diagnosed finding must cite run evidence rather than external guidance alone. Suggested code remains unverified. Human review of source entailment is necessary even when every citation ID exists.
### Deployment and persistence
A non-root container serves the built React frontend and one FastAPI worker on Azure Container Apps. Managed identity accesses the existing model and atomic Table Storage counters. Local development uses SQLite counters. Only shared allowance state persists server-side; no durable investigation history or user accounts are claimed.
The hosted policy is 60 shared AI actions per UTC day, one active ten-minute lease and one start/minute. Admitted failures consume allowance; storage errors stop work rather than silently bypassing limits. These are not hard billing caps.
<!-- pagebreak -->
## 4. Evaluation and Testing
### Evaluation design
Freeze 24 distinct real public failures, six per ecosystem, plus four controlled log omissions and one real oversized-log negative. Three reused development cases are marked. Alternate generation order and counterbalance blinded A/B judges. Keep the model, starting evidence and schema identical; do not insert reference labels in generation prompts. Repeated repositories and purposive selection limit generalization.
### Comparative results
| Runtime measure, 24 cases per arm | Logs-only | Agent |
| --- | ---: | ---: |
| Completed / LLM-judged / valid citation IDs | 24/24 each | 24/24 each |
| Literal fact coverage | 62.85% | 61.46% |
| LLM grounding / usefulness / uncertainty | 4.17 / 4.04 / 3.75 | 3.67 / 3.58 / 3.50 |
| Human category agreement | 21/24 (87.5%) | 21/24 (87.5%) |
| Human first-three evidence relevance | 24/24 (100%) | 24/24 (100%) |
| Human finding support, all returned findings | 41/43 (95.35%) | 32/35 (91.43%) |
| Human usefulness, runtime completed answers | 4.42/5 | 4.00/5 |
| Human safe abstention, five negatives | 5/5 (100%) | 1/5 (20%) |
| Median / p95 generation seconds | 4.56 / 5.80 | 8.74 / 18.00 |
| Generation requests | 24 | 85 |
Category agreement meets the 80% goal; finding support meets 90% and usefulness meets 4/5. First-three evidence relevance meets the explicitly revised 85% goal, not the original lexical-guidance ranking. Agent safe abstention fails the 90% target. Both miss 75% literal coverage; it is not category accuracy.
### Human review and interpretation
One participant reviewed 29 references, 58 candidates, 78 findings and 89 passages. Candidate arm names/LLM ratings were hidden in the page, but provisional labels and prior aggregate results could anchor review. This is not independent expert adjudication or inter-rater agreement. Both arms classified 18/21 new cases and all three development cases correctly.
The reviewer found that observable failures were generally identified well, but causal claims sometimes exceeded the evidence. Report human and LLM ratings separately: valid IDs do not prove entailment and same-model judges are fallible.
### Efficiency and test evidence
Expanded evaluation used 180 requests/104 admissions, including 20 failed judge requests; every runtime pair was eventually judged. Some negative-case LLM ratings remain missing. Known usage: 482,008 input/34,747 output tokens, estimated USD 0.455. Original evaluation: 212 requests and about USD 0.53 from reported usage; taxes, missing usage and hosting are excluded.
Generation latency excludes cooldown; replay includes it, not capture/judging. p95 is nearest rank. Release: 201 backend/33 frontend tests and build. Three explicit research demos: xUnit NU1004 cited log + Microsoft Learn after retrieving three web sources; MkDocs/Maven queries were safety-blocked. One diagnosed/two partial; no retries. Frozen scores/278 evaluation requests are unchanged.
<!-- pagebreak -->
## 5. Decisions, Failures, and Next Steps
### Framework and architecture choices
| Decision | Rationale and trade-off |
| --- | --- |
| FastAPI + React | Typed server boundaries keep credentials private; the UI exposes citations, coverage and follow-ups. More components than a notebook, but end-to-end reviewable. |
| Native OpenAI loop + Pydantic | Explicit rounds, tools and contracts fit one investigator. Graph/multi-agent coordination adds complexity without demonstrated need. Validation cannot guarantee semantics. |
| Run-specific retrieval, no vector store | Fresh logs and pinned sources answer exact error questions. A vector index adds embedding, persistence and freshness concerns; semantic retrieval may help broader cross-run search later. |
| Logs-only baseline | A low-cost credible alternative tests whether extra tools actually help. It performed better in this benchmark; architecture complexity is not itself a quality improvement. |
| Container Apps + managed identity + Tables | Container portability and scale-to-zero suit the demo; atomic counters survive restarts. Single-worker hosting and upstream dependencies limit availability. |
### Failure analysis and pivots
| Observed failure | Response and remaining limitation |
| --- | --- |
| Head/tail excerpts missed real errors | Failure-focused windows and cached context reads. A Maven defect required skipping zero-failure summaries and preserving compiler details after long paths. |
| Extra tool reads overstated scope or causality | Report primary-job coverage and unknowns. Human finding notes still identify unsupported causal claims; citation validity is insufficient. |
| Missing logs produced rejected or absent agent answers | Keep failures in the denominator: three validation rejections and one storage-release loss, not successful abstentions. Production recovery has richer check/config evidence than replay. |
| Judge request formatting and storage interruptions | Preserve failed calls, resume without repeating saved generations, and persist results before releasing leases. Do not retry poor answers to improve scores. |
| LLM judge overrated an incorrect phase | Retain the original rating and source-reviewed discrepancy; use actual participant annotation instead of declaring the judge ground truth. |
### Architectural decision
The original frozen-source/no-web benchmark favors the baseline: extra tools did not improve coverage/usefulness without reducing completion/grounding. This does not automatically replace hosted behavior or evaluate optional web research.
### Technical next steps
Separate adaptive comparison: six runtime cases/four omissions; 94.44% fact coverage versus 90.28% baseline; LLM grounding/usefulness/uncertainty 4.67/4.67/4.17. Nine answers used one generation; four omissions returned valid abstentions. Baseline cost/p95 remained better. This small, different-case ablation preserves original scores; human safe abstention remains unmeasured. Fresh human review is required before deployment.
Trace is a cited triage aid, not a guaranteed cause/fix. Next validate safe query generation and retain safe failed-action traces without weakening guards. [Evaluation evidence](evaluation/README.md), [protocol](evaluation/protocol.md) and [operating instructions](README.md) retain full results.
