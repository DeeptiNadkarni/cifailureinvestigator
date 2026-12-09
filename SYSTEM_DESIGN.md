# Trace / CI Failure Investigator
## System Design Document | [Live app](https://ca-ci-trace-dev-f35e.lemonflower-337fd59c.southindia.azurecontainerapps.io)
**Scope:** Read-only investigation of one public GitHub Actions failure.
**Runtime:** Python 3.12, FastAPI, React/TypeScript. **AI:** Azure OpenAI, native bounded tool loop.

## 1. Executive Summary
Trace connects a failed job's observed output to repository context at the run's fixed commit. It returns cited findings, human-checkable next steps and explicit unknowns. The primary user is a developer triaging a failed build, not an operator delegating autonomous fixes. Fluent output is not proof: typed validation checks reference integrity, while human review checks whether claims actually follow from the evidence.

## 2. Scope and Data Contracts
Support covers Python/pytest, JavaScript/TypeScript/npm, .NET/dotnet and Java/Maven. Sample up to three failed jobs from the first 100, inspect one primary job deeply, and read other jobs only for a specific comparison. Private repositories, arbitrary URLs, code execution, repository writes and verified-fix claims are outside scope.
An Evidence record holds an ID, kind, bounded content, source URL and provenance. A Diagnosis holds status, summary, cited findings and unknowns. Sources are fixed to the run SHA; citations expose original log/file line numbers. Browser results are ephemeral; downloadable reports are local files. Server persistence is limited to shared usage counters.

## 3. Logical Architecture
```mermaid
flowchart TB
    U["Developer / React dashboard"]
    A["FastAPI / request validation"]
    G["Public GitHub / logs and pinned files"]
    L["Azure Tables / atomic allowance"]
    R["Evidence selection / cached source windows"]
    M["Azure OpenAI / bounded tool loop"]
    W["Optional Tavily / extracted web passages"]
    V["Pydantic / citation and output checks"]
    O["Cited result / unknowns and local export"]
    U --> A
    A --> G
    A --> L
    G --> R
    R --> M
    M --> W
    M --> V
    V --> O
```
**Figure 1.** Logical dependencies, not deployment replicas. FastAPI obtains the shared admission before source collection; retrieved tool results return to the same loop. External guidance is context, never proof of this run's cause.
<!-- pagebreak -->
## 4. Processing and Recovery
Validate the canonical run URL and public visibility; collect run/jobs and the fixed head SHA. Enforce bounded downloads, redact known secret patterns and select failure-focused windows before initial generation. Preserve original lines and omission markers. Literal-query/range tools reuse cached full bounded sources instead of repeatedly downloading logs.
The adaptive candidate first requests a structured answer without tools; valid diagnoses or missing-log abstentions stop there. Unresolved readable-log cases and explicit follow-ups may use targeted tools. Search only for a remaining error/version/compatibility question, with configuration, safe query and budget; otherwise skip. Compact snapshots keep four rounds/six tools, 20K input/6K output and 1,500 output/call.
Missing logs trigger matched check output/annotations, pinned workflow/configuration and bounded commit-change recovery. Configuration shows intended commands, not execution or failure. Partial findings describe known facts and missing evidence; synthesis errors produce visibly labeled facts-only output. No automatic rerun, patch application or source execution occurs.

## 5. Design Choices and Trade-offs
| Choice | Reason and alternative considered |
| --- | --- |
| Run-specific agentic RAG | Exact errors and commit context matter more than broad troubleshooting notes. Cached source windows avoid stale cross-run matches. The original lexical-guidance corpus was removed; embeddings/vector search add indexing and freshness costs without evidence of benefit for this single-run scope. |
| Native SDK loop + Pydantic | One investigator needs explicit budgets, typed output and inspectable tool decisions. LangGraph/LangChain or multiple agents add state/coordination complexity without a demonstrated need here. Schema validity still cannot prove entailment. |
| FastAPI + React | Typed backend boundaries isolate credentials and source access; a responsive UI makes evidence/coverage and follow-up state reviewable. A single-page form alone would not adequately expose investigation context. |
| Adaptive escalation | A direct answer avoids unnecessary reads when logs establish the failure. Targeted tools resolve a named gap; external research is optional, never runtime proof. Scored comparisons disable web; separate live checks test integration. |
| Container Apps + managed identity | A non-root container packages UI/API together; scale-to-zero suits a small demo. Azure Tables provide cross-restart atomic allowance state; SQLite is local-only. This is not a high-availability guarantee. |

## 6. Trust, Reliability and Evidence
Treat repository/log/web content as untrusted data. Allowlist routes/tools, constrain redirects and fixed-commit file reads, and keep credentials server-side. No arbitrary URL browsing or command execution is available. Each finding needs run evidence; web citations cannot replace it. Redaction and citation-ID checks do not guarantee semantic support or protection against unknown secrets or injection.
The hosted default is 60 shared actions/UTC day, one active ten-minute lease and one start/minute. Storage failures stop admissions rather than bypass limits. Follow-ups consume fresh admissions. These controls are not hard dollar caps.
The no-web 24-case review gave 87.5% category agreement; agent support 91.43%, usefulness 4/5, abstention 20%. Logs/files ground observed failures, not deeper causes. Adaptive coverage was 94.44%; new human scores remain unmeasured, baseline cost/p95 better. Three explicit live follow-ups gave one xUnit log + web citation; MkDocs/Maven queries were safety-blocked. Demos are not scored gains; small samples limit generalization. Scores stay frozen; no candidate deployment. See [evaluation](evaluation/README.md) and [protocol](evaluation/protocol.md).
