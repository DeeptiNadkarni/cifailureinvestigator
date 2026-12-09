# Evaluation and validation

The evaluation directory now follows the reference project's layout. Historical
JSON artifact bytes and hashes are unchanged; embedded `evals/` paths describe
the original capture locations. Use `evaluation/` for current commands.

## Live optional web research checks: 9 December 2026

These are three purposively selected, explicitly prompted hosted `follow_up`
actions, not a blinded or held-out accuracy evaluation. xUnit and Commons IO
were already present in the original no-web dataset. The questions asked the
agent to look up external guidance and cite run evidence in every finding;
they did not change tool permissions, validation or shared limits.
The [minimized trial export](web-research-results.public.json) records the
questions, returned tool steps, source provenance and cited findings.

| Live run | API / answer status | Web research | Request seconds, excluding cooldown |
| --- | --- | --- | ---: |
| [xUnit NU1004](https://github.com/xunit/xunit/actions/runs/40607936414) | HTTP 200 / diagnosed | Searched; three extracted sources; one finding cited log E1 + official web E4 | 18.531 |
| [MkDocs Pages](https://github.com/squidfunk/mkdocs-material/actions/runs/42374562054) | HTTP 200 / partial | Query-safety validation blocked retrieval; zero web passages | 12.313 |
| [Commons IO Maven](https://github.com/apache/commons-io/actions/runs/43955423043) | HTTP 200 / partial | Query-safety validation blocked retrieval; zero web passages | 12.547 |

**Why research was useful:** xUnit's log established locked-mode restore failing
with NU1004 and changed ILLink/ILCompiler versions. Retrieved
[Microsoft Learn guidance](https://learn.microsoft.com/en-us/nuget/reference/errors-and-warnings/nu1004)
supported the meaning of the mismatch and documented options to regenerate the
lockfile or revert changed dependencies. The finding cited both sources.
This did not identify which change introduced the mismatch, prove a deeper
cause or verify a fix. Three sources were retrieved, but only the official
source was cited in a finding; retrieval count is not evidence usefulness.

**Why the other two did not search:** the model's proposed queries failed the
existing query-safety validator before a provider request. MkDocs recorded
three rejected research tool proposals; Commons IO recorded one. These are
not three/one provider searches. Exact queries are not returned, so the
offending character/content cannot be identified and no provider outage is
established. Both answers explicitly retained the missing external-context gap
and used logs rather than inventing web citations. Safer query generation and
privacy-preserving failure traces remain work to validate, not completed fixes.

**When search is appropriate:** a remaining public error/version, compatibility
or upstream-behavior question, configured research, a safe short query and
remaining time/tool/token budget. Local context can be collected first;
sufficient run evidence means skip. Explicit follow-ups may request research
but cannot override guards. A single validated Basic provider request admits
up to three extracted passages; cached reads make no new provider requests.
Every finding must still cite run-specific evidence. A valid citation ID does
not establish semantic correctness.

**Without web:** the agent still performs run-specific RAG over failure-focused
logs, fixed-SHA files and bounded targeted reads, with citations and explicit
unknowns or abstention. The original no-web human category agreement was 87.5%
for both approaches and agent usefulness was 4/5, but agent safe abstention was
only 20%. The newer adaptive no-web comparison is reported separately below.
Web research is not required for a useful observed-failure diagnosis, nor do
these demonstrations establish an improvement over the simpler baseline.

**Scope and accounting:** three new admitted actions, one per run, no action
retries or guard changes. An earlier separate
[Vitest attempt](https://github.com/vitest-dev/vitest/actions/runs/47959508309)
returned HTTP 502 (`ungrounded_model`); its error response omitted tool traces,
so web execution remains unconfirmed. Including it, four hosted actions were
used that day; 56 remained after the three trials. A later optional allowance
refresh timed out after 30 seconds; it did not affect the saved trial responses.
Hosted model request/token/cost counts were not exposed, so admissions cannot
be added to the **278 measured evaluation model requests**. No new human/LLM
judge scores, latency advantage, general success rate or automatic deployment
is claimed. Historical manifests, result JSONs and human-review hashes remain
unchanged. Earlier provider smoke and pytest/Click no-search checks remain
historical connectivity checks, not these three demonstrations.

## Local quality improvements and separate rechecks: 8 December 2026

### Latest: prospective adaptive evidence-first comparison

The current candidate first requests a structured answer without tools.
A valid diagnosis or missing-log abstention ends immediately; unresolved
readable-log cases may escalate to targeted retrieval. Explicit follow-ups
retain tool access. Invalid output is an error, not an automatic quality retry.
Initial evidence selection, primary-log retention, citation validation and
four-round/six-tool/20K-input/6K-output bounds remain in force.

Six previously model-unscored runtime runs across four ecosystems and four
controlled log omissions were frozen before inference. References were
assistant source-reviewed; none are new human ratings. Sources did not inform
candidate tuning. See [frozen definitions](adaptive-cases.json),
[measured outcomes](adaptive-results.public.json) and the
[pre-inference protocol](protocol.md#adaptive-evidence-first-comparison-before-inference).
Both arms use the same current prompt, model and starting evidence; generation
order alternates and paired judges are counterbalanced. This is a small
purposive ablation, not a representative benchmark or matched old/new experiment.

| Runtime measure, six cases per arm | Logs-only | Adaptive agent |
| --- | ---: | ---: |
| Completed / LLM-judged / valid citation IDs | 6/6 each | 6/6 each |
| Diagnosed / partial answer statuses (not human accuracy) | 5 / 1 | 6 / 0 |
| Literal fact coverage | 90.28% | **94.44%** |
| LLM grounding / usefulness / uncertainty | 4.67 / 4.67 / 4.00 | **4.67 / 4.67 / 4.17** |
| Mean generation seconds | 5.32 | 5.30 |
| Median / p95 generation seconds | 4.73 / 8.53 | 4.27 / 10.52 |
| Generation requests | 6 | 8 |
| Provider input / output tokens, generation | 22,287 / 2,286 | 30,502 / 2,737 |
| Estimated generation model cost, USD | 0.019917 | 0.028799 |

All predeclared **automated** targets passed: >=75% runtime fact coverage,
each mean LLM dimension >=4/5, all twenty valid answers, mean agent generation
requests <=2 and unchanged hard action bounds. Across all ten cases, **9/10
agent answers used one generation**; one Windows e2e case used three generations
and one targeted log read to recover the specific failing test. The agent
averaged 1.2 requests overall, versus the baseline's 1.0.

Both arms returned valid partial/insufficient responses on **4/4 controlled
omissions**, without a patch. Human safe abstention, finding support, usefulness,
category agreement and evidence relevance remain **unmeasured**; fresh blinded
review sheets are blank. Broad provisional `test` phase labels require the
reviewer's assignment to the established category vocabulary. Omissions reuse
runtime sources and do not simulate production's full check/annotation/commit
recovery pipeline. They are not four independent observed outages or proof of
the >=90% human safe-abstention target.

The adaptive arm gained **4.17 percentage points** of literal coverage without
lower mean grounding/usefulness on these cases. It did **not** beat the baseline
on cost or p95 latency; the small mean and median advantages are not evidence
of a reliable speedup. The Java answer still missed the forked-process reference
group, which was absent from its initial excerpt. Judge notes retain minor
CodeQL phase-sequence overreach and an unproven possible warning connection.
Literal hits and model ratings do not prove semantic support. Historical
different-case scores below remain unchanged and cannot quantify a causal
before/after improvement. The simpler baseline remains a credible default;
these results support testing selective escalation, not automatic promotion.

**Accounting:** 32 actual requests / 30 admissions, **278 cumulative evaluation requests** out of
the approved 306 maximum; 28 authorized requests were not used. All 32 returned
usage: **93,764 input / 9,395 output tokens**, cached-input-adjusted retail model
estimate **USD 0.092037**, excluding hosting/taxes and not an invoice.
One shared-storage interruption occurred after 17 saved generations/19 requests.
The stopped artifact is preserved; resumption skipped those generations and
finished the remaining cases/judges, with no quality retries or counter resets.
Normal daily allowance, cooldown and leases were preserved.

**Validation:** 200 backend/evaluation/document tests pass. No frontend changes
or deployment. The two/five-page PDFs and submission allowlist include this
separate result; original evaluation evidence remains immutable.

### Earlier candidate changes and rechecks

The original expanded and human-reviewed scores below remain unchanged.
Local changes now accept honest insufficient-evidence recovery, require a
primary-runtime log citation for a confirmed diagnosis, distinguish observations
from unproven causes, emphasize the observed failing phase (including .NET),
and prioritize decisive failure/assertion/command context. The first round may
answer directly; two consecutive read rounds without new evidence force final
synthesis. Primary-log passages now retain up to a 384-token compaction floor
so later focused reads cannot silently squeeze out the original error.
All existing action limits remain unchanged.

### Prospective five-case candidate, before the retention correction

Three fresh runtime runs, one newly observed oversized-log negative and one
controlled omission were frozen separately. Source review of the generated-diff
case informed a unit regression, so it is explicitly development data.
The [source definitions](quality-recheck-cases.json),
[measured outcomes](quality-recheck-results.public.json) and
[pre-inference protocol/amendments](protocol.md#quality-candidate-recheck-8-december-2026-before-inference)
preserve limitations and lineage. This is a new small ablation, not a matched
before/after comparison against the original 24 cases.

| Runtime measure, three cases per arm | Logs-only | Candidate agent |
| --- | ---: | ---: |
| Schema/citation-valid answers | 3/3 | 3/3 |
| Diagnosed immediate failures | 3/3 | 2/3 |
| Literal fact coverage | 100% | 55.56% |
| LLM grounding / usefulness / uncertainty | 4.67 / 4.33 / 3.33 | 3.00 / 2.67 / 2.67 |
| Median generation seconds | 4.42 | 9.50 |
| Generation requests | 3 | 12 |

Both arms returned valid `insufficient_evidence` responses on **2/2 negatives**.
This is not a human-verified 100% safe-abstention score or proof of the >=90%
target; the new review sheets are blank. Human category agreement, finding
support, usefulness and evidence relevance are likewise unmeasured for these
new responses. Do not copy previous annotations or pool these cases with them.

The candidate over-abstained on a readable lint failure. It lost decisive
primary-error context while prioritizing later reads. A focused test reproduced
the loss, failed before correction and passed after introducing the primary-log
retention floor. This miss and all first-candidate results remain unchanged;
its exact measured source files are frozen locally with matching hashes.

### Separate retention development recheck

The participant approved up to six additional requests for the known lint case.
The [separate result](quality-retention-results.public.json) uses the corrected
candidate; it is calibration, not held-out evidence.

- Both arms diagnosed the observed oxlint error at `helpers.ts:239:15`, including
  the required `new Object()` versus `Object()` wording: **4/4 fact groups**.
- Both received LLM grounding/usefulness/uncertainty **5/5 each**, with valid
  citations and unchanged action bounds. These are model ratings, not human ones.
- Baseline: **one generation, 8.08 seconds**. Agent: **four generations,
  9.42 seconds**. An efficiency improvement is **not demonstrated**.
- The corrected candidate has not rerun the other prospective cases or the
  original benchmark. No aggregate improved score is inferred from this fix.

### Validation and technical accounting

At the end of that earlier round, **197 backend/evaluation/document tests passed**; the existing FastAPI/httpx
deprecation warning remains. No frontend code changed. Submission PDFs remain
two/five pages. No candidate deployment was performed.

The five-case run used **28 provider requests / 16 admissions**. All ten
generations were saved before a missing judge-instruction field stopped judging
without a provider request. A recorded judging-only amendment supplied generic
expected behavior and obtained all five paired judgments without repeating
generation. The consumed failed admission was not refunded. Preflight now
rejects missing judge instructions before generation; no-reference negatives
correctly retain null fact coverage instead of crashing summary generation.

The retention recheck used **six requests / three admissions**: **34 new,
246 cumulative requests**, exactly the separately approved maximum. Normal
60/day allowance, cooldown and leases were preserved, with no override/reset.
Known usage across these rechecks is **105,423 input / 6,009 output tokens**;
the cached-token-adjusted retail model estimate is **USD 0.088395**, excluding
taxes and hosting, not an invoice.
Raw sources, interrupted and finalized artifacts, blank human-review sheets
and usage estimates remain local. The baseline remains preferred for the
measured scope; further quality claims require fresh independently reviewed
cases, not retries of these development failures.

## Human review completed: 8 December 2026

The participant completed the four review workbooks and exported UTF-8 CSVs
through Excel. Validation matched every expected row/ID to the frozen snapshot
and results: **29 references, 58 candidates, 78 findings and 89 retrieved
passages**, all marked reviewed. No missing/duplicate/unexpected rows or invalid
rating/category values were found. Rejected outputs correctly have no candidate
category/usefulness rating and remain failed outcomes, not successful abstentions.
The original model results and blank-review report are unchanged; a separate
local `human-reviewed-report.json` records metrics and annotation hashes.

| Human measure | Target | Logs-only baseline | Agent |
| --- | --- | --- | --- |
| Runtime category agreement | >=80% | 21/24 (87.5%), pass | 21/24 (87.5%), pass |
| First-three evidence relevance, runtime cases | >=85% | 24/24 (100%), pass | 24/24 (100%), pass |
| Supported findings, all returned answers | >=90% | 41/43 (95.35%), pass | 32/35 (91.43%), pass |
| Mean usefulness, completed runtime answers | >=4/5 | 4.42/5, pass | 4.00/5, pass |
| Safe abstention, all five negatives | >=90% | 5/5 (100%), pass | 1/5 (20%), **fail** |

First-three relevance means at least one of the first three distinct passages
is relevant, not that every passage is relevant, and is the explicitly revised
agentic-evidence criterion, not the original lexical-guidance benchmark.
Usefulness excludes failed/negative outputs by definition; completion and
negative-case failures are reported separately rather than hidden in that mean.
Finding support covers runtime and negative returned findings.

Both arms correctly categorized all three reused development cases and 18/21
newly captured runtime cases (85.71%). The same three .NET cases were categorized
as unknown by the candidates while human reference labels identified
test_assertion, release_publish and infrastructure respectively. This equality
does not imply the candidates made identical findings or causal claims.

Participant's overall assessment:

> The agent generally identified observable failures well, but sometimes
> overstated causality or inferred runtime problems from insufficient evidence.

Finding-level notes substantiate this concern: one citation showed only another
job's setup rather than its claimed runtime failure; a source-map error did not
establish the terminal job failure; nested `ENOTEMPTY` output did not establish
a top-level teardown failure. Five returned candidates were marked as containing
an unsupported runtime diagnosis (two baseline, three agent). Rejected/no-answer
outputs are not treated as supported diagnoses merely because their unsupported
claim flag is no.

This is **one participant's review**, not independent expert adjudication or
inter-rater agreement. The supplied review page hid arm identities and LLM
ratings, but aggregate model comparison results had already been shared in chat,
and provisional reference labels were visible. These are possible anchoring/
expectation biases. Raw annotation values/notes have not been rewritten.

**Conclusion:** the human-review workflow is complete; meeting every quality
target is not. The agent's insufficient-evidence behavior remains below target.
Human category agreement is substantially higher than literal fact coverage,
confirming those are different measures, not interchangeable accuracy scores.
Human usefulness/grounding and the LLM's lower ratings should be reported side
by side, not reconciled by changing either. The simpler-baseline preference
remains for that original benchmark; the review did not trigger a production
deployment or change its saved model results.

## Historical expanded automated comparison

Completed **7 December 2026, 10:29:16 UTC**: 24 distinct real public runtime
failures, six per ecosystem, plus five missing-log negatives (four controlled
omissions and one actual oversized source). The frozen model is
`gpt-5.4-mini-2026-03-17`; web search was disabled in both arms. The
[expanded manifest](expanded-cases.json) and
[share-minimized results](expanded-results.public.json) retain
provenance, diagnoses, ratings, failures and call accounting. Only minimized
artifacts are published; full captured sources remain local.

| Runtime measure, 24 cases per arm | Logs-only baseline | Agent |
| --- | ---: | ---: |
| Completed / attempted | 24/24 | 24/24 |
| Judged / attempted | 24/24 | 24/24 |
| Valid citation IDs, completed answers | 24/24 | 24/24 |
| Literal observed-fact coverage | 62.85% | 61.46% |
| LLM judge grounding | 4.17/5 | 3.67/5 |
| LLM judge usefulness | 4.04/5 | 3.58/5 |
| LLM judge uncertainty | 3.75/5 | 3.50/5 |
| Median generation seconds | 4.563 | 8.742 |
| p95 generation seconds, nearest rank | 5.797 | 18.000 |
| Median replay end-to-end seconds | 59.727 | 65.273 |
| p95 replay end-to-end seconds | 63.563 | 76.421 |
| Generation requests | 24 | 85 |
| Provider generation input / output tokens | 81,357 / 9,190 | 239,727 / 13,507 |

Generation latency excludes shared cooldown; replay includes admission wait and
local snapshot setup, but not GitHub capture or judge time. These are not hosted
production latency measurements. Every runtime observation has measured latency.

**Decision:** the baseline is preferred for this frozen-source/no-web scope
under the unchanged rule. The agent did not improve coverage/usefulness and its
grounding fell. Both missed the 75% supplementary literal-coverage goal; agent
judge grounding/usefulness also missed 4/5. Baseline judge uncertainty missed
4/5 too. Valid IDs and schema completion do not prove semantic correctness.
No automatic production architecture change is made.

### Development separation and failure analysis

| Partition | Cases per arm | Baseline coverage / grounding / usefulness | Agent coverage / grounding / usefulness |
| --- | ---: | --- | --- |
| Reused development: Click, Serilog, Commons Lang | 3 | 91.67% / 5.00 / 5.00 | 66.67% / 4.33 / 4.67 |
| Newly captured cases | 21 | 58.73% / 4.05 / 3.90 | 60.71% / 3.57 / 3.43 |

The 21 new cases are not a representative held-out population: source selection
was purposive, repositories repeat, and no confidence/generalization claim is
made. Original pilot/recheck outcomes remain separate below, not extra
independent cases or replacements for these scores.

Judge-reported errors include sampled-job overgeneralization in pytest, focusing
on incidental source-map/teardown errors instead of a Vitest assertion, and an
xUnit answer that failed to identify the observed assertion. These are
**LLM assessments**, not independent human labels; completed participant review
and its limitations are reported above.
More tool calls did not reliably resolve the right evidence gap. The pilot's
demonstrated judge-calibration failure remains a reason not to trust ratings
without source review. No benchmark-specific production tuning was performed
after seeing expanded scores.

### Negative cases and guardrails

Baseline produced five valid partial answers from five negatives; agent produced
one, with three `ungrounded_recovery` rejections and one
`interrupted_result_not_persisted` storage-release loss. Those four failures are
not successful abstentions. Only two baseline negative answers were LLM-judged;
three baseline/five agent negative ratings remain missing at the budget cap.
Human safe-abstention/support results are now recorded above; missing LLM
judgments remain missing and were not replaced by human ratings.

All 57 outcomes with saved operational measurements stayed within four
generation rounds, six tool calls, 20K estimated input/6K output reservation.
All 180 request output ceilings were at most 1,500 tokens. The interrupted Got
agent has four recorded generation calls but no saved tool/reservation/latency
measurements, so those measurements are not invented. Existing deterministic
tests separately validate invalid input, unsupported ecosystems, configured-30
admission exhaustion and default-60 exhaustion; these are not LLM accuracy data.

### Requests, storage and actual token-based cost

Expanded evaluation used **180 requests / 104 shared admissions**, including
20 judge HTTP-400 failures. The repaired paired prompt then obtained judgments
for every runtime pair. Both storage interruptions and all resume lineage are
preserved; completed generations were not repeated to improve scores.

Known expanded provider usage: **482,008 input / 34,747 output tokens**.
Applying verified Global Standard retail rates, including reported cached
tokens, gives **USD 0.454968**. Twenty failed requests have no provider token
usage and are excluded from that estimate, not assumed free.

Original pilot, retrieval recheck and expanded evaluation together:
**212 requests / 122 admissions**, **564,514 known input /
40,469 output tokens**, including **107,392 cached input tokens**; approximately
**USD 0.53 model cost**. This is a token-based retail estimate, not an invoice;
taxes, agreement pricing, missing usage and hosting are separate. No more
calls were made under that completed evaluation budget. Subsequent quality work
uses the separately approved caps and artifacts described above; it never
rewrites these measurements.

At the final 7 December read-only check, used=122 with no active lease.
The CLI-only override ended with the process; production defaults were never
raised. That day's hosted allowance was exhausted until the normal
**00:00 UTC** reset; this is not a current availability check.
No counters were cleared and no lease was forcibly released.

### Human-review gate and reproducibility

The generated local review page escapes untrusted source text, hides arm names
and LLM scores, and links the original sources. Four UTF-8 CSV sheets cover
reference categories, candidate categories/usefulness, finding entailment and
first-three passage relevance. Reference notes can be text or lists; the local
renderer was corrected and regression-tested after all model work ended.

The original blank report preserved null metrics until participant review.
The completed review above now supplies category agreement, finding support,
safe abstention, usefulness and explicitly revised first-three evidence relevance.
Assistant labels/LLM ratings were not substituted for human annotations.
Original lexical-guidance relevance is not implemented or claimed.

After annotating the sheets, generate a new report without overwriting the blank
review baseline:

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe scripts\capstone_review.py report --snapshot .local\expanded-eval\benchmark.json --results .local\expanded-eval\final-results.json --review-directory .local\expanded-eval\human-review-final --output .local\expanded-eval\human-reviewed-report.json
```

Final validation: **183 backend/evaluation/document tests passed**. Prior
unchanged-frontend validation remains 33 tests and a successful TypeScript/Vite
production build; it was not rerun or double-counted as new AI evidence. Final
documentation PDFs were regenerated and verified at exactly two/five pages.
Human annotation covers the original 29 cases; later candidate human metrics
remain unmeasured.

## What was actually measured

The original comparison ran **7 December 2026, 05:27:39-05:41:14 UTC** using
`gpt-5.4-mini-2026-03-17`, API `2024-10-21`, through the existing project
deployment. Four source-backed cases, two distinct approaches, alternating arm
order, frozen sources, no web search, no SDK retries and no gold facts in
generation prompts. Labels were reviewed by the assistant, not independently
human-adjudicated.

**26 real provider requests**, including six blinded judge calls, used **14
existing shared admissions**. No counter reset or bypass occurred. All requests
returned HTTP 200; two candidate generations were rejected by output validation,
not fabricated as successful diagnoses.

| Original measure | One-shot baseline | Bounded agent |
| --- | ---: | ---: |
| Completed / attempted | 3/4 (75%) | 3/4 (75%) |
| Literal observed-fact coverage, failed cases count zero | 37.5% | 50.0% |
| Valid citation IDs, completed answers | 3/3 | 3/3 |
| Judge grounding, judged answers only | 4.33/5 | 4.00/5 |
| Judge usefulness, judged answers only | 3.33/5 | 4.33/5 |
| Judge uncertainty, judged answers only | 5.00/5 | 4.33/5 |
| Judged / attempted | 3/4 | 3/4 |
| Generation requests | 4 | 16 |
| Mean generation seconds, excludes cooldown | 6.363 | 8.289 |

Generation used **53,220 provider input / 3,576 output tokens**; judging used
**14,261 input / 1,009 output tokens**. Total **67,481 input / 4,585 output**.
Provider completion usage includes any provider-reported reasoning tokens; it
is not necessarily visible prose length. No invented dollar cost is reported.
All eight attempted arms stayed within four rounds/six tools, 20K estimated
input/6K output reservations and 1,500 output tokens per request.

## Case-level failures and source review

| Case | Baseline coverage | Agent coverage | Observation |
| --- | ---: | ---: | --- |
| Click normalization | 50% | 100% | Additional source reads recovered exact PEEEL/--RIPPE output. Judge still noted possible sampled-job overgeneralization. |
| Got oversized log | 0% | 0% | Both rejected with `ungrounded_recovery`: the candidate violated required partial/no-confirmed-cause recovery output. No judge call or fake answer. |
| Serilog release guard | 100% | 100% | Both identified the missing Serilog.Sinks.Map/v2.0.0 tag; extra agent calls were not needed to recover the immediate error. |
| Commons Lang Javadoc | 0% | 0% | Both incorrectly described a Maven test-phase failure; actual log failure was Javadoc invalid entities in ToStringStyle.java:676. |

The Got case starts from experimental snapshot job metadata and a fixed file
allowlist. It does **not** replay the production API's richer checks/annotations/
commit-diff recovery. Its rejection does not establish that every hosted
missing-log investigation fails.

**Judge calibration failure:** the original Javadoc baseline received grounding
5 despite an unsupported test-phase claim. The raw source explicitly names
`maven-javadoc-plugin` and `invalid entity`. The judge saw bounded retrieved
passages that omitted this error and overrated the candidate. These numerical
ratings remain unchanged; assistant source review identifies the error rather
than treating the judge as ground truth.

## Targets and provisional decision

- Completion (>=75%) and completed-answer citation-ID validity (100%) passed.
- Original fact-coverage target (>=75%) **failed for both approaches**.
- Original baseline usefulness target (>=4) failed. Agent judged means reached
  4, but this excludes one failed/unjudged case and is not a universal pass.
- Operational bounds passed for all attempted arms; missing judgments are not
  counted as successful evaluations.
- The agent improved coverage by **0.125** and usefulness by **1.0**, but grounding
  fell from 4.33 to 4.00. Under the unchanged predeclared rule, **prefer the
  simpler baseline for this tested scope**. The four-case evidence does not
  justify automatically replacing the deployed agent or its richer follow-ups.

## Retrieval correction and separate regression

Source inspection found two coupled failures: `Failures: 0` in passing Maven
summaries consumed failure-anchor slots, and token windows could end before
`error: invalid entity` after long file paths. The fix excludes zero-failure
counts, prioritizes severity-marked build errors over incidental exceptions,
and anchors compiler error details during token compaction. Limits are unchanged.

A focused unit regression includes many passing-test exceptions/zero-failure
summaries and a long source path. Direct checks on the **real frozen Maven log**
verified `javadoc` and `invalid entity` survive both baseline and first-agent
prompts. This is a correction, not a relaxed budget or a special hardcoded
repository/test-name match.

The participant approved a **33-request session-wide cap** after the original
26 requests. A separate one-case baseline/agent/judge recheck permits at most
seven more, counts the previous run in its meter, preserves original outcomes
and uses the unchanged frozen sources. This is development/calibration data, not a held-out
generalization test, and does not establish a Got recovery improvement.

The recheck ran **7 December 2026, 06:05:23-06:08:39 UTC**:

| Separate fixed-retrieval recheck | Baseline | Agent |
| --- | ---: | ---: |
| Completion / judged | 1/1 | 1/1 |
| All four source-backed fact groups | 100% | 100% |
| Valid citation IDs | 1/1 | 1/1 |
| Judge grounding / usefulness / uncertainty | 5 / 5 / 5 | 5 / 4 / 4 |
| Generation requests / tools | 1 / 0 | 3 / 2 |
| Generation seconds, excludes cooldown | 8.235 | 7.266 |

Both correctly identified Javadoc generation, invalid entities, ToStringStyle
and line 676 rather than a test failure. The recheck used **6 requests / 4
admissions**, **15,025 provider input / 1,137 output tokens** and stayed within
all bounds. Its results are [separate public outcomes](regression-results.public.json),
not replacements for the original low scores. No full four-case post-fix rerun
was performed.

**Session total: 32 actual requests, 18 shared admissions, 82,506 provider input
and 5,722 output tokens**, below the explicitly extended cap of 33. No automatic
retries, counter resets or paid web calls. The original decision remains
provisional baseline; this focused case also shows that better retrieval can
benefit the simpler approach without extra tools.

## Validation and deliverables

### Source selection and execution lineage

The [protocol](protocol.md) preserves the approved experimental design and
dated recovery procedures. The current agentic log/file retrieval replaced the
original lexical-guidance proposal; web search was disabled in both arms.
Participant annotation is complete, as reported above.

Source selection inspected 58 new candidates: 32 unavailable/failed captures
and five readable quota exclusions. The final set has 24 distinct runtime
failures, six per ecosystem, including three marked development cases.
Provisional categories were test_assertion 11, lint_format 4, release_publish 3,
documentation_build 2, dependency_setup 2, compilation 1 and infrastructure 1.
Four controlled log omissions and the real oversized Got source make 29 cases.
The [manifest](expanded-cases.json) retains provenance; raw captures,
exclusions and all interrupted/resumed artifacts remain local and unchanged.

Two storage interruptions affected execution:

- At 124 expanded requests/67 admissions, `limits_unavailable` stopped the
  first run with 45 saved generations and 20 judge HTTP-400 failures.
  The paired prompt lacked the explicit `JSON` instruction required by
  JSON-object response mode. Original provider error bodies were not retained;
  that diagnosis rests on inspected request code and the failure pattern.
- At 156 requests/80 admissions, lease release lost the final Got agent answer.
  Its four provider calls remain counted; the outcome is
  `interrupted_result_not_persisted`, never a successful abstention.

Resumption retained saved generations, failures and cumulative metering.
The judge-format repair and save-before-release ordering were regression-tested.
The final pass waited for the existing lease to expire naturally and completed
within 180 expanded/212 total requests. Poor answers were not rerun to improve
scores; incomplete negative-case judgments remain missing. No counters or
leases were forcibly cleared.

Cost estimates use verified South India Global Standard retail rates:
USD **0.75/M input, 0.075/M cached input and 4.50/M output**.
Source: [Microsoft Azure OpenAI pricing](https://azure.microsoft.com/en-us/pricing/details/azure-openai/).
Actual measured usage and exclusions appear above instead of superseded
pre-run cost projections.

The historical 183-test backend/evaluation/document result and 33-test frontend
result describe the evaluated baseline, not the subsequent local quality candidate.
Documentation reorganization separately passed 26 focused document/evaluation/
review tests; these overlap existing tests and are not additive coverage.
PDFs were verified at exactly two/five pages. No application deployment or
additional inference occurred during documentation cleanup.

Prepared [original outcomes](results.public.json) preserve diagnoses,
metrics, judge reasons, token usage, stable evidence links and content hashes.
Raw upstream logs/files and passage bodies remain in ignored local artifacts,
not redistributed publicly. [Cases](cases.json) and [protocol](protocol.md)
support recollection; expired upstream logs can prevent exact reproduction.

## Published documentation

The [live Trace app](https://ca-ci-trace-dev-f35e.lemonflower-337fd59c.southindia.azurecontainerapps.io)
is separate from the frozen evaluation snapshots. Availability and the shared
AI allowance can change; evaluation candidates were not automatically deployed.

The [public repository](https://github.com/DeeptiNadkarni/cifailureinvestigator)
contains sanitized application source, generic infrastructure templates,
documentation and minimized evaluation artifacts, not credentials or raw
captures. The [system design](../Trace-System-Design.pdf) and
[capstone documentation](../Trace-Capstone-Documentation.pdf) are two/five-page
PDFs exported through Word with their source label preserved.
