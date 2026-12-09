import { FormEvent, useEffect, useState } from "react";
import { actionLabels, type ActionRequest, type Investigation, type InvestigationAction } from "./types";
import { downloadText } from "./downloads";

export function issueDraft(result: Investigation): string {
  return [
    `# CI investigation: ${result.run.owner}/${result.run.repo}`,
    "", `Run: ${result.run.url}`, `Commit: ${result.run.sha}`,
    ...(result.comparison ? [`Compared run: ${result.comparison.url} (${result.comparison.conclusion})`, `Compared commit: ${result.comparison.sha}`] : []),
    "", "## Summary", result.diagnosis?.summary || "No diagnosis is available.",
    "", "## Findings",
    ...(result.diagnosis?.findings.flatMap(f => [
      `### ${f.title}`, f.explanation, `Evidence: ${f.evidence_ids.join(", ")}`, `Suggested next step: ${f.recommendation}`, "",
    ]) || []),
    "## Still unknown", ...(result.diagnosis?.unknowns?.map(text => `- ${text}`) || ["- Not recorded."]),
    "", "## Evidence sources", ...result.evidence.map(e => `- ${e.id}: ${e.title}${e.url ? ` — ${e.url}` : ""}`),
    "", "AI-generated findings for human review. Citation IDs were checked, not semantic truth. No fix was applied or verified.",
  ].join("\n");
}

export default function FollowUps({ result, disabledReason, loading, onAction }: {
  result: Investigation; disabledReason: string | null; loading: boolean; onAction: (request: ActionRequest) => Promise<void>;
}) {
  const [action, setAction] = useState<InvestigationAction>("follow_up");
  const [question, setQuestion] = useState("");
  const [comparisonUrl, setComparisonUrl] = useState("");
  const [issue, setIssue] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const patch = result.patch;
  const submitReason = disabledReason
    || (action === "follow_up" && !question.trim() ? "Enter a follow-up question or choose an unresolved question above."
      : action === "check_later" && !comparisonUrl.trim() ? "Enter the later run URL to compare." : null);
  useEffect(() => { setIssue(null); setDownloadError(null); }, [result]);
  function download(text: string, filename: string) {
    try {
      downloadText(text, filename);
      setDownloadError(null);
    } catch (error) {
      console.warn("Could not download the draft.", error);
      setDownloadError("Download could not start. Select and copy the draft text instead.");
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (submitReason) return;
    void onAction({
      run_url: result.run.url, action,
      ...(["follow_up", "draft_fix"].includes(action) ? { question: question.trim() } : {}),
      ...(["compare_success", "check_later"].includes(action) && comparisonUrl.trim() ? { comparison_run_url: comparisonUrl.trim() } : {}),
    });
  }
  return <section className="panel followup-panel" aria-labelledby="followup-title">
    <div className="panel-header"><h3 id="followup-title">Continue the investigation</h3><span className="count">Read-only actions</span></div>
    <div className="followup-body">
      <p className="muted">One shared slot per AI action. Always read-only.</p>
      <div className="followup-actions" role="group" aria-label="Follow-up actions">
        {(["follow_up", "compare_success", "draft_fix", "check_later"] as const).map(value => <button type="button" className="secondary" key={value} aria-pressed={action === value} disabled={loading} onClick={() => setAction(value)}>{actionLabels[value]}</button>)}
        <button type="button" className="secondary" onClick={() => setIssue(issueDraft(result))}>Create issue draft (no AI slot)</button>
      </div>
      <form className="followup-form" onSubmit={submit}>
        {["follow_up", "draft_fix"].includes(action) && <>
          <div className="question-header">
          <label htmlFor="followup-question">{action === "draft_fix" ? "Fix focus (optional)" : "Follow-up question"}</label>
          {action === "follow_up" && !!result.diagnosis?.unknowns?.length && <div className="question-shortcuts">{result.diagnosis.unknowns.map((text, i) => <button type="button" className="secondary" key={i} disabled={loading} onClick={() => setQuestion(`Investigate this unresolved question: ${text}`.slice(0, 600))}>Explore unknown {i + 1}</button>)}</div>}
          </div>
          <textarea id="followup-question" maxLength={600} rows={2} required={action === "follow_up"} value={question} onChange={event => setQuestion(event.target.value)} placeholder={action === "draft_fix" ? "For example: inspect the package installation step for a small, justified edit." : "What would you like the agent to investigate next?"} disabled={loading} />
        </>}
        {["compare_success", "check_later"].includes(action) && <>
          <label htmlFor="comparison-url">{action === "check_later" ? "Later run URL" : "Successful run URL (optional)"}</label>
          <input id="comparison-url" type="url" maxLength={300} required={action === "check_later"} value={comparisonUrl} onChange={event => setComparisonUrl(event.target.value)} placeholder="https://github.com/owner/repo/actions/runs/123456" disabled={loading} />
          <p className="muted">{action === "compare_success" ? "Leave blank to find the latest earlier success among 30 recent results." : "A passing run can show recovery, but cannot prove a suggested fix caused it."} Comparisons require the same repository, workflow, branch, event and job name.</p>
        </>}
        {action === "draft_fix" && <p className="muted">The agent may decline to draft a patch when no code change is justified. Any patch is untested and based only on inspected files at the original commit.</p>}
        {submitReason && <p id="followup-status" className="muted" role="status">{submitReason}</p>}
        <button type="submit" className="primary" disabled={!!submitReason} aria-describedby={submitReason ? "followup-status" : undefined}>{loading ? "Working..." : `Run: ${actionLabels[action]}`}</button>
      </form>
      {patch && <div className="draft-output">
        <h3>Untested patch draft</h3><p className="muted">Base commit: <code>{patch.base_sha}</code>. {patch.validation}</p>
        <ul>{patch.caveats.map((text, i) => <li key={i}>{text}</li>)}</ul>
        <pre tabIndex={0}>{patch.diff}</pre>
        <button className="secondary" type="button" onClick={() => download(patch.diff, `ci-fix-${result.run.id}.patch`)}>Download patch draft</button>
      </div>}
      {result.action === "draft_fix" && !patch && <p className="recommendation"><strong>No patch was drafted.</strong> Review the findings and unresolved questions in Diagnosis; the agent did not return a concrete source edit.</p>}
      {issue !== null && <div className="draft-output">
        <h3>Issue draft — review before posting</h3>
        <label htmlFor="issue-draft">Editable issue draft</label>
        <textarea id="issue-draft" rows={12} value={issue} onChange={event => setIssue(event.target.value)} />
        <button className="secondary" type="button" onClick={() => download(issue, `ci-issue-${result.run.id}.md`)}>Download issue draft</button>
        <p className="muted">Prepared locally from the displayed findings. No issue was created on GitHub.</p>
      </div>}
      {downloadError && <p role="alert">{downloadError}</p>}
    </div>
  </section>;
}
