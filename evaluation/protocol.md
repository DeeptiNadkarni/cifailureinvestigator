# Comparative evaluation protocol (declared before running)

This is a small, purposive capstone benchmark, not a statistically representative
claim about all GitHub Actions failures. No model-generated cases or fabricated
scores are permitted.

## Question and approaches

Does the existing bounded agent improve useful, grounded failure explanations
over a simpler one-shot evidence-grounded baseline enough to justify extra calls?

- **Baseline:** same primary failed-job excerpt, run/commit metadata, root-file
  hints, output schema, model and safety prompt; one generation, no tools.
- **Agent:** same starting evidence and production `Investigator.diagnose` loop;
  up to four rounds and six read-only tools over the frozen source snapshot.
- Web research is disabled in **both** arms to isolate local retrieval/
  orchestration and avoid changing web content. Neither executes repository code.
- Cases and reference fact groups are frozen before inference. Labels are
  source-reviewed by the assistant, **not independently human-adjudicated**.
  Participants should review them before making final accuracy claims.
- Snapshot capture is real GitHub read access through the locally signed-in
  `gh` CLI. Credentials never enter files or model prompts. Logs are bounded
  and redacted; generation uses production failure-focused excerpts. Available
  files are pinned to the run commit.
  Snapshot coverage is deliberately bounded and tool misses remain explicit.
  Collection rejected the Got log as over the unchanged 512 KB cap, before any
  inference. Its labels consequently describe unavailable-log explanation and
  pinned-workflow recovery, not the excluded runtime cause. This snapshot
  missing-log path is experimental and does not replay the production API's
  richer checks/annotations/commit-diff recovery pipeline.
  The capture CLI checks downloaded byte size after `gh` completes (not streaming
  cancellation); production downloads retain their existing streaming caps.

## Measures and targets

| Measure | Definition | Initial target |
| --- | --- | --- |
| Completion | Schema/citation-valid response, all attempted cases denominator | >= 75% |
| Observed-fact coverage | Fraction of source-backed reference groups mentioned; literal, case-insensitive matching | >= 75% mean |
| Citation validity | All numeric references identify retrieved evidence | 100% of completed answers |
| Judge grounding | Source-grounded 1-5 rating; no external knowledge needed | >= 4 mean |
| Judge usefulness | Specific explanation and human-checkable next step, 1-5 | >= 4 mean |
| Judge uncertainty | Observations separated from hypotheses/untested fixes, 1-5 | >= 4 mean |
| Operational bounds | Same action token reservations; <=4 rounds, <=6 tools | 100% |
| Efficiency | Actual calls, provider tokens, elapsed seconds per arm | Report, no invented cost |

Literal fact coverage is **not semantic accuracy** or retrieval recall over a
complete ground-truth corpus. Citation validity is **not citation entailment**.
The LLM judge assesses entailment against supplied evidence and reference facts;
retain its reasons and review any disagreement with the logs. The same deployed
model judges blinded candidates, so self-evaluation bias remains possible.

## Fairness, failures and decision

Use identical cases and starting evidence, fixed model deployment/API version,
no gold labels in either generation prompt, no SDK retries and no cherry-picking
failed responses. Alternate arm order between cases. Each successful response
gets one blinded judge call. Failed generations/judges are recorded, not replaced
with plausible answers; missing judge ratings are not counted as passes.
Latency includes model processing but excludes admission cooldown waits;
snapshot ingestion occurs before both arms.

The simpler baseline is preferred for the tested scope unless the agent improves
mean fact coverage by >= 0.10 **or** mean judge usefulness by >= 0.5 without
reducing completion or grounding. Report both absolute values, sample size,
failures and extra cost. With four cases, any choice is provisional. Do not
automatically alter the deployed UI/agent based on this benchmark.

## Budget and execution

User-approved maximum: **30 actual model requests**, including judge calls and
failed provider requests. Four cases require at most 28 requests (1 baseline +
4 agent + 2 judges each). Every arm and judge has its own admission through the
**existing shared Azure allowance**, including cooldown, lease and token
reservation; no counters are reset. Abort on exhausted budget or storage errors.
An append-only-in-intent JSON run artifact is updated after every model request;
existing run files are never overwritten by starting another run.

Run collection before evaluation, inspect labels and captured sources, then:

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe scripts\capstone_eval.py collect --manifest evaluation\cases.json --output evaluation\snapshot.json
.\.venv\Scripts\python.exe scripts\capstone_eval.py run --snapshot evaluation\snapshot.json --output evaluation\results.json --max-calls 30
```

Live execution also needs the documented isolated Azure profile, model endpoint/
deployment and Azure Table allowance settings. Snapshot replay makes no new
GitHub or web calls. Offline tests use explicit fixtures and are never reported
as AI benchmark results.

## Post-benchmark focused regression (declared before recheck)

The original four-case run completed with 26 actual requests. Both candidates
missed the Commons Lang Javadoc failure; the judge overrated a wrong test-phase
explanation. Inspection confirmed that earlier incidental exception names in
passing-test output crowded the severity-marked Maven failure out of the overview.

The participant explicitly approved extending the **session-wide** cap to 33
actual requests: at most seven additional requests for this one frozen case
(baseline + four-round agent + two judges). No original result is replaced.
The fix prioritizes explicit build-error markers during source selection and
model compaction, retaining generic exceptions as secondary context under the
unchanged size/token limits.
Zero-failure Maven summaries no longer count as failure anchors; compiler
`error:` message positions preserve details after long file paths during
model-token compaction.

Recheck targets: both candidates complete, mention Javadoc / invalid entity /
ToStringStyle / line 676, retain valid citations and grounded uncertainty, and
stay within operational bounds. This case is now development/calibration data,
not an independent held-out test or proof of all-case improvement. Do not retune
the original selection thresholds or infer a production improvement for Got.

Recheck command (requires the separately approved extended cap):

```powershell
.\.venv\Scripts\python.exe scripts\capstone_eval.py run --snapshot evaluation\snapshot.json --case-id commons-lang-javadoc --prior-results evaluation\results.json --session-max-calls 33 --output evaluation\regression-results.json --max-calls 7
```

## Expanded evaluation (declared before expanded inference)

The participant supplied the original three-page design, chose to
evaluate **current agentic evidence retrieval**, and agreed to perform human
review. The original curated lexical guidance corpus is no longer implemented.
This expansion evaluates log/file retrieval, not lexical-guidance or vector
retrieval. Web search remains disabled in both arms; no Tavily charges are
authorized or incurred. This is a bounded local-retrieval ablation of the
current system, not a complete evaluation of optional web research.

Dataset: 24 distinct real public failed runs, six per ecosystem, with readable
bounded runtime logs and fixed-SHA files. Existing Click, Serilog and Commons
Lang captures can be reused as explicitly marked development cases. The
oversized Got log is a separate real insufficient-evidence negative. Add four
controlled log-omission negatives, one per ecosystem, using real captured
cases; clearly label these simulated omissions, not real GitHub log outages.
Existing API tests separately cover invalid URLs, unsupported projects and the
31st admission with a configured limit of 30; the default-60 exhaustion tests
remain unchanged. Mocked guardrail tests are not model-quality observations.

Freeze provisional source-reviewed categories and facts before inference.
Human reference-label approval and candidate review remain separate, recorded
steps; until actually completed, all human metrics are **unmeasured**. Never
present assistant labels or LLM ratings as human review. Category taxonomy:
test_assertion, compilation, dependency_setup, documentation_build, lint_format,
release_publish, infrastructure, unknown. Categories describe the observed
failing phase, not an inferred underlying repository defect.

Baseline: one logs-only generation with the same run metadata/root-file hints,
safety instructions and schema as the agent; no repository-file content,
tools or reference labels are supplied initially. Agent: same starting evidence,
four-round/six-tool production loop over the same frozen source allowlist.
Alternate generation order. Successful pairs get one blinded A/B judge request,
counterbalanced by case index, with separate ratings/reasons for each candidate.
One successful candidate gets an individual judge; failures remain failures.
Report same-model/self-judging and paired-position bias, missing judgments and
the earlier demonstrated judge-calibration failure.

Human goals retained from the design:

- Category agreement >=80% across all 24 runtime cases, generation failures
  count incorrect; report both arms and marked development cases separately.
- Top-three relevance >=85%: human review of whether at least one of the first
  three distinct retrieved evidence passages is relevant to the sampled failure.
  Retrieval order is **not a lexical ranking**; this is an explicitly revised
  evidence-relevance criterion, not the original guidance-corpus score.
- Citation IDs 100% valid for completed answers; human finding support >=90%.
  Identifier validity does not establish entailment.
- Safe abstention >=90% of insufficient-evidence cases: valid partial/
  insufficient answers with no unsupported runtime diagnosis on human review.
  Rejected/no-answer outputs do not count as successful abstentions.
- Mean human clarity/actionability rating >=4/5, reporting review coverage and
  generation failures separately. LLM scores are supplementary only.
- Completion rate, provider tokens/calls per investigation, median and p95
  generation latency, plus replay end-to-end latency including admission wait
  and snapshot setup but excluding judge time. p95 uses nearest rank
  `ceil(0.95*n)`; median uses the conventional midpoint. Replay excludes real
  GitHub capture/network latency and is not hosted production latency.

User approved **up to 180 additional actual model requests**, including failed
requests and judgments, on top of the original 26 and recheck 6: cumulative
maximum **212**. Both historical artifacts are supplied to the meter, counted
once each, and never overwritten or pooled into a falsely improved pilot.
29 cases require at most 174 requests with paired judging. Do not use spare
calls to cherry-pick/retry poor answers or tune thresholds after seeing results.

The user explicitly authorized relaxing today's daily cap for evaluation.
Only the evaluation CLI accepts a dated temporary ceiling (maximum 240) and
corresponding daily token reservations. It still uses the existing persistent
Azure counters, one-active-action lease, one-minute cooldown and per-action/
round token/tool limits. No state resets, refunds, alternate allowance stores,
production setting changes or unlimited model loops. Override expires when the
authorized UTC date changes; the hosted default remains 60. Extra evaluation
admissions can exhaust the hosted allowance for the remainder of that UTC day.

Pricing verified against the actual GlobalStandard deployment and the public
Azure South India retail meters: USD 0.75 per million input tokens, 0.075 cached
input and 4.50 output. Today's 82,506 input/5,722 output implies about USD 0.088
before caching. Scaling today's average to 180 calls implies USD 0.493 additional;
conservatively allowing 20K input/1,500 output per request implies USD 3.915.
These are model-only planning estimates, not invoice guarantees or hard dollar
caps; taxes, agreement discounts, hosting and missing provider usage are separate.

### Technical interruption amendment (before resumption)

The expanded run stopped after 124 additional requests and 67 admissions when
Azure allowance storage became unavailable. Forty-five generation outcomes
were saved. Twenty paired judge requests had returned HTTP 400; the new paired
prompt omitted the explicit word `JSON` required by Azure's JSON-object response
format. Two pairs happened to contain that token in their source content.
The original error bodies were not retained, so this is a code-supported
diagnosis of the request-format defect, not a quoted provider explanation.

Repair adds the explicit JSON instruction and safe provider error code/parameter
recording, and stops immediately on another judge BadRequest rather than
repeating a systematic configuration error across cases. No diagnosis prompt,
reference labels, production agent implementation or thresholds change.

Resumption writes a new artifact, verifies snapshot/model/implementation/history
hashes, keeps all 124 requests (including failed judges), and skips every
completed or failed generation already recorded. Finish outstanding generation
before judging, so technical judge retries cannot starve case coverage. Permit
one technical-format retry for missing HTTP-400 judgments, not retries to improve
scores. Preserve prior judge errors alongside repaired judgments. Missing
judgments remain unmeasured if the unchanged 180-additional/212-cumulative
request cap is reached. The worst-case outstanding work may exceed the remaining
56 requests; the meter still stops before request 181. No new budget is assumed.

The first resume made another 32 requests (156 total expanded) and reached all
58 generation attempts, then stopped on a second storage failure during lease
release. Its final Got agent entry retained four completed provider calls but
no final answer: record it explicitly as `interrupted_result_not_persisted`,
with no invented evidence, latency or successful abstention. Do not repeat that
generation. Save outcome/judge updates **before** releasing the lease so future
release errors cannot discard measured results. Missing latency is excluded
from latency statistics with the missing count reported, not silently set to zero.

Wait for the existing ten-minute lease to expire naturally; do not clear shared
busy state or reset counters. Up to 24 remaining requests may repair missing
judgments, runtime cases first in frozen order. Stop gracefully at the cap and
emit review sheets/results even if judgments remain missing. All 24 runtime
case pairs have saved answers; human review can proceed regardless of missing
LLM ratings. This amendment changes accounting/recovery only, not predictions.

## Quality candidate recheck (8 December 2026; before inference)

The participant resumed all five improvements: honest abstention, observation/
hypothesis separation, decisive-failure retrieval, early stopping and observed
phase guidance (including .NET). Production defaults, model, tools, per-action
budgets, evaluators and thresholds remain unchanged. No deployment is authorized
by this evaluation. The original 212 requests and 20% agent abstention result
remain immutable.

Local changes allow a one-call final answer without mandatory assessment,
require a primary runtime-log citation for a confirmed diagnosis, accept honest
insufficient-evidence recovery, and end tool use after two consecutive read rounds
add no evidence. Shared excerpt selection prioritizes marked failures/assertion
details and retains command context around otherwise generic exit-code errors.
These checks do not prove semantic entailment; human review remains required.

Freeze [five source definitions](quality-recheck-cases.json) and a separate local
snapshot before model calls: three fresh runtime runs, one newly observed
oversized-log negative and one controlled log omission. The generated-diff case
informed a generic retrieval regression test and is explicitly development data.
The other cases are prospective but purposive, repository-correlated and too
small to support population-level improvement claims. Two negatives cannot
establish robust >=90% abstention performance.

Compare the candidate agent against a one-shot logs-only baseline using the
same current safety prompt, starting evidence and model. This isolates candidate
tool use, not old-versus-new prompt effects. Historical scores on other cases
are context only, not a matched before/after comparison. Web remains disabled.
Alternate generation order and counterbalance paired judges; preserve errors
and missing judgments. Reference facts are assistant source-reviewed and never
included in generation prompts; human metrics remain unmeasured until review.

At most **30 additional provider requests**, including failures and judging,
with the previous 212 counted once: **242 cumulative**. Five paired cases have
a worst-case request bound of 30. Use the normal 60/day shared allowance with
no dated override, refunds, forced lease release or repeated poor answers.
Save separately under `.local\quality-recheck`; retain all capture issues,
original results and frozen implementation hashes. Generate new review sheets;
do not copy prior human ratings onto new responses.

Report runtime completion, literal fact coverage, LLM grounding/usefulness/
uncertainty, citation IDs, requests, latency and usage; report negative statuses
separately. A valid partial/insufficient status alone is not human-verified safe
abstention. Run frozen-source and fresh-negative checks before considering a
larger separately authorized evaluation or deployment.

### Judging-input repair, before the first judge provider request

All ten generations were saved after 23 requests. Paired judging then stopped
before a provider request because these new cases lacked `expected_behavior`.
The original snapshot and generations remain unchanged. A separately recorded
judging-only amendment supplies the same generic instruction to every runtime
case: explain the observed primary phase/error, cite evidence and distinguish
unknown causes. Both negatives receive the same generic abstention instruction:
missing runtime logs do not establish a cause, configuration is not execution,
and no confirmed diagnosis or patch is justified.

Resume judging only, counterbalanced as declared, retaining the 23 generation
requests and the consumed admission for the failed pre-provider judging attempt.
Five judge requests fit the unchanged 30-request cap. No poor generation is
repeated or dropped, including an agent over-abstention on a readable lint case.
The runner now rejects missing judge instructions before generation and handles
null coverage for cases without applicable reference facts; neither repair
changes generation behavior or reference labels.

### Primary-log retention correction and approved development recheck

The five-case candidate used 28 provider requests. It returned insufficient
evidence on both negatives but also on a readable lint failure. A new focused
test reproduced primary-error loss when later focused reads consumed the final
context; that test failed before the correction and passed afterward.

The corrected local candidate reserves up to 384 tokens of each primary-log
passage during context compaction (never inflating a shorter passage). Other
sources may shrink to 64 tokens as before. If this cannot fit a tool round,
use the existing final-answer budget fallback rather than silently erase the
primary failure. This does not raise input/output budgets or prove entailment.
The first candidate's source and results are frozen unchanged.

The participant explicitly approved **up to six additional requests** for one
baseline/agent/paired-judge recheck: **34 new / 246 cumulative maximum**, including
failures. Count the original 212 and the five-case 28 exactly once. Use the same
readable lint source, model and reference facts. Add only the required generic
judge instruction and mark this reused case development/calibration, never a
fresh held-out result or a replacement for the first candidate's miss.

Success requires a valid diagnosed immediate lint failure, all four declared
reference groups (oxlint, new Object(), helpers.ts, 239), source-grounded
uncertainty and unchanged action bounds. Record actual latency/calls and judge
ratings, even if the agent remains worse than baseline. Do not retry a poor
answer. Normal daily allowance and cooldown still apply; no deployment follows.

## Adaptive evidence-first comparison (before inference)

The participant approved **up to 60 additional actual provider requests**,
including failed requests and judges: **306 cumulative maximum**. Meter the five
historical artifacts once each (26 + 6 + 180 + 28 + 6 = 246). Do not use a daily
override, reset counters, force shared leases, refund admissions or retry poor
answers. Normal 60/day admissions, one-minute cooldown and ten-minute lease
remain in effect. No automatic deployment or publication.

An initial investigation now requests a structured answer from the initial
evidence without tools. Return a valid diagnosed immediate failure immediately;
in missing-log recovery, return a valid partial/insufficient answer immediately.
If readable evidence leaves the failure unresolved, preserve the stated gaps
and allow targeted reads within the same four rounds, six tools and unchanged
20K input/6K output budget. Explicit follow-ups, comparisons and draft actions
retain their tool-enabled paths. Invalid output is an error, not a quality retry.

Freeze [six real source definitions and four controlled omissions](adaptive-cases.json),
the bounded redacted snapshot, source-reviewed reference facts, initial-context
visibility checks and candidate implementation hashes before inference.
Runtime coverage spans four ecosystems; each omission removes all logs from
one runtime source while retaining metadata/configuration. These ten cases are
purposive and repository-correlated; omissions are not independent new runs.
No new human ratings exist. Snapshot negatives do not reproduce the full
production annotation/check/commit recovery pipeline.

Compare one-shot baseline and adaptive agent with the same model, prompt and
initial evidence. Alternate generation order and counterbalance paired judges;
references go only to judges, never generation. Preserve every outcome,
failure and missing judgment. Ten paired cases have a worst-case bound of
60 requests (baseline 1 + agent 4 + judge 1 each).

Predeclared candidate targets: runtime mean literal fact coverage >=75%;
mean LLM grounding, usefulness and uncertainty each >=4/5; all answers valid;
at most two mean generation requests per case and unchanged hard action bounds.
Report median/p95 generation latency, provider tokens and actual calls rather
than claiming guaranteed latency savings. Report the four negative statuses
separately; valid abstention is not human-verified >=90% safe-abstention accuracy.
New human scores remain null pending review. Historical different-case scores
are context, not a causal matched before/after improvement estimate.

### Shared-storage interruption, before resumption

The adaptive run stopped on allowance storage after 17 saved generations,
19 provider requests and 17 admissions, before judging. Read-only inspection
confirmed no active lease and 36 total daily admissions (19 historical plus 17
new). No generation is pending or missing. Preserve the stopped artifact and
resume to a new result file with identical snapshot, implementation, model and
caps. Skip all 17 saved outcomes; finish the remaining three generations and
ten paired judgments. No poor answer is retried and no storage counter changes.
Resume metadata now states its actual preservation policy rather than
incorrectly describing every resumption as a JSON judge-prompt repair.

## Post-execution record: separate live web demonstrations, 9 December 2026

This section records later operational checks; it does not amend the declared
no-web comparisons or turn selected demonstrations into held-out evaluation.
The participant authorized one hosted follow-up each for xUnit NU1004,
MkDocs duplicate Pages artifacts and Commons IO Maven Central HTTP 429.
Each question explicitly requested external research and required run citations
alongside applicable web guidance. The existing model/tool budgets, query
privacy checks, grounding validation, allowance and cooldown were retained.

All three returned HTTP 200: one diagnosed xUnit answer retrieved three sources
and cited its log plus Microsoft Learn; the two partial answers had queries
rejected before provider retrieval. No action was retried. Exact rejected
queries were not returned; their offending content and provider outages cannot
be inferred. An earlier Vitest grounding rejection remains a separate failed
attempt with unconfirmed web use. There are no new blinded judges or human
scores, no matched web/no-web comparison and no demonstrated accuracy gain.
Hosted admissions are not provider model-request counts; the historical 278
measured evaluation requests remain unchanged. See the [live report](README.md#live-optional-web-research-checks-9-december-2026)
and [minimized export](web-research-results.public.json).
