import { FormEvent, MouseEvent, useCallback, useEffect, useRef, useState } from "react";
import { actionLabels, type ActionRequest, type Investigation } from "./types";
import FollowUps from "./FollowUps";
import HelpGuide from "./HelpGuide";
import { downloadText, investigationReport } from "./downloads";

const ecosystemNames: Record<string, string> = { python: "Python / pytest", javascript: "JS & TS / npm", dotnet: ".NET / dotnet", java: "Java / Maven" };
type Allowance = { limit: number; used: number; remaining: number; resets_at: string; busy: boolean; retry_after_seconds: number; token_budget_available: boolean };
type Theme = "dark" | "light";
const resultSections = ["diagnosis", "evidence", "followup"] as const;
type ResultSection = typeof resultSections[number];

function savedTheme(): Theme {
  try {
    return localStorage.getItem("trace-theme") === "light" ? "light" : "dark";
  } catch (error) {
    console.warn("Could not read the saved theme preference.", error);
    return "dark";
  }
}

function CitationText({ text }: { text: string }) {
  return <>{text.split(/(\[E[1-9]\d*\])/g).map((part, i) =>
    /^\[E[1-9]\d*\]$/.test(part)
      ? <a key={i} className="inline-citation" href={`#evidence-${part.slice(1, -1)}`}>{part}</a>
      : part,
  )}</>;
}

export default function App() {
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const [themeNotice, setThemeNotice] = useState<string | null>(null);
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [ready, setReady] = useState<boolean | null>(null);
  const [allowance, setAllowance] = useState<Allowance | null>(null);
  const [allowanceError, setAllowanceError] = useState<string | null>(null);
  const [failure, setFailure] = useState<{ message: string; id?: string } | null>(null);
  const [result, setResult] = useState<Investigation | null>(null);
  const [history, setHistory] = useState<Investigation[]>([]);
  const [reportError, setReportError] = useState<string | null>(null);
  const [filter, setFilter] = useState("all");
  const [resultSection, setResultSection] = useState<ResultSection>("diagnosis");
  const active = useRef<AbortController | null>(null);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  const refreshAllowance = useCallback(async (signal?: AbortSignal) => {
    if (signal?.aborted) return;
    const controller = new AbortController();
    const abort = () => controller.abort();
    signal?.addEventListener("abort", abort, { once: true });
    const timeout = window.setTimeout(abort, 15_000);
    try {
      const response = await fetch("/api/allowance", { signal: controller.signal });
      if (!response.ok) throw new Error("Allowance unavailable");
      const body: Allowance = await response.json();
      if (!signal?.aborted) { setAllowance(body); setAllowanceError(null); }
    } catch {
      if (!signal?.aborted) { setAllowance(null); setAllowanceError("Shared allowance unavailable. Investigations are paused."); }
    } finally {
      window.clearTimeout(timeout);
      signal?.removeEventListener("abort", abort);
    }
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "light" ? "#fafcf9" : "#0b0f16");
    try {
      localStorage.setItem("trace-theme", theme);
      setThemeNotice(null);
    } catch (error) {
      console.warn("Could not save the theme preference.", error);
      setThemeNotice("Theme applies to this visit only; browser storage is unavailable.");
    }
  }, [theme]);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/readyz", { signal: controller.signal }).then(r => setReady(r.ok)).catch(() => setReady(false));
    void refreshAllowance(controller.signal);
    return () => { controller.abort(); active.current?.abort(); };
  }, [refreshAllowance]);
  useEffect(() => {
    if (!loading) return;
    const timer = window.setInterval(() => setElapsed(n => n + 1), 1000);
    return () => window.clearInterval(timer);
  }, [loading]);
  useEffect(() => { setReportError(null); if (result) resultHeading.current?.focus(); }, [result]);
  useEffect(() => {
    if (loading || (!allowanceError && (!allowance || allowance.remaining === 0 || !allowance.token_budget_available
      || (!allowance.busy && allowance.retry_after_seconds <= 0)))) return;
    const controller = new AbortController();
    const delay = allowanceError ? 15_000 : allowance?.busy ? 5000 : Math.max(1000, (allowance?.retry_after_seconds || 0) * 1000);
    let timer: number;
    async function refresh() {
      await refreshAllowance(controller.signal);
      if (!controller.signal.aborted) timer = window.setTimeout(() => void refresh(), delay);
    }
    timer = window.setTimeout(() => void refresh(), delay);
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [allowance, allowanceError, loading, refreshAllowance]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    await runAction({ run_url: url.trim() });
  }

  async function runAction(payload: ActionRequest) {
    if (loading) return;
    const controller = new AbortController();
    active.current = controller;
    setLoading(true); setElapsed(0); setFailure(null);
    // The backend work is bounded separately; disconnecting does not cancel its thread.
    const timeout = window.setTimeout(() => controller.abort(), 300_000);
    try {
      const response = await fetch("/api/investigate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload), signal: controller.signal,
      });
      const body = await response.json();
      if (!response.ok) {
        setFailure({ message: body.error?.message || "The investigation could not complete.", id: body.error?.request_id });
      } else {
        if (result) setHistory(previous => [...previous, result].slice(-5));
        setResult(body as Investigation);
        setFilter("all");
        setResultSection("diagnosis");
      }
    } catch (error) {
      setFailure({ message: error instanceof Error && error.name === "AbortError"
        ? "Stopped waiting for this investigation. Server work may finish in the background; no repository changes are made."
        : "Could not reach the investigator. Check the backend connection and try again." });
    } finally {
      window.clearTimeout(timeout); setLoading(false); active.current = null;
      void refreshAllowance();
    }
  }

  function downloadReport(current: Investigation) {
    try {
      downloadText(investigationReport(current, history), `ci-investigation-${current.run.id}.md`, "text/markdown;charset=utf-8");
      setReportError(null);
    } catch (error) {
      console.warn("Could not download the investigation report.", error);
      setReportError("Report download could not start. Please try again.");
    }
  }

  const evidence = result?.evidence.filter(e => filter === "all" || e.kind === filter) || [];
  const allowancePauseReason = allowanceError || (!allowance ? "Checking shared allowance..."
    : allowance.remaining === 0 || !allowance.token_budget_available ? "Daily allowance exhausted. Please return after reset."
    : allowance.busy ? "Another AI action is running. Availability refreshes automatically."
    : allowance.retry_after_seconds > 0 ? `Waiting for the shared cooldown (up to ${allowance.retry_after_seconds}s). Availability refreshes automatically.`
    : null);
  const actionPauseReason = loading ? "An AI action is in progress."
    : ready !== true ? "The investigator is not ready. Reload the page to check again." : allowancePauseReason;
  function selectResultSection(section: ResultSection) {
    setResultSection(section);
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    window.requestAnimationFrame(() => {
      document.getElementById("result-tabs-start")?.scrollIntoView({ block: "start" });
    });
  }
  function followCitation(event: MouseEvent<HTMLElement>) {
    const anchor = (event.target as HTMLElement).closest<HTMLAnchorElement>('a[href^="#evidence-"]');
    if (!anchor || !/^#evidence-E[1-9]\d*$/.test(anchor.hash)) return;
    event.preventDefault();
    setFilter("all");
    setResultSection("evidence");
    const targetId = anchor.hash.slice(1);
    window.requestAnimationFrame(() => {
      const target = document.getElementById(targetId) as HTMLDetailsElement | null;
      if (target) {
        target.open = true;
        target.scrollIntoView({ block: "start" });
        target.querySelector("summary")?.focus();
        window.history.replaceState(null, "", `#${targetId}`);
      }
    });
  }
  function showLogAvailability(event: MouseEvent<HTMLAnchorElement>) {
    event.preventDefault();
    setResultSection("evidence");
    window.requestAnimationFrame(() => {
      const target = document.getElementById("log-issues-title");
      const details = target?.closest("section")?.querySelector("details");
      if (details) details.open = true;
      target?.scrollIntoView({ block: "start" });
      target?.focus();
    });
  }
  return (
    <div className={`app-shell${result ? " has-result" : ""}`}>
      <a href="#main" className="skip-link">Skip to investigation</a>
      <header className="topbar">
        <a href="/" className="brand" aria-label="Trace home"><span className="brand-symbol">⌁</span> trace<span className="brand-divider">/</span><span className="brand-sub">CI investigator</span></a>
        <div className="topbar-right"><span className="read-only"><span className="dot" /> Read-only by design</span><button type="button" className="secondary theme-toggle" aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Light theme" : "Dark theme"}</button><span className="version">MVP · 01</span></div>
      </header>
      <main id="main">
        {themeNotice && <p className="theme-notice muted" role="status">{themeNotice}</p>}
        <section className="hero">
          <div className="eyebrow"><span className="small-line" /> FROM RED BUILD TO REAL CONTEXT</div>
          <h1>Your build failed.<br /><span>Find the signal.</span></h1>
          <p className="hero-description">Turn a failed GitHub Actions run into an evidence-backed investigation. Logs, source, and troubleshooting knowledge — connected, not guessed.</p>
          <div className="capabilities"><span>↳ Public repositories</span><span>◈ Fixed-commit evidence</span><span>⌘ Human stays in control</span></div>
        </section>

        <div className="workspace-tools">
        <section className="input-panel" aria-labelledby="input-title">
          <div className="run-entry">
          <div className="panel-caption"><span className="section-index">01</span><h2 id="input-title">Start with a failed run</h2><span className={`service-status ${ready ? "online" : ""}`}>{ready === null ? "Checking configuration" : ready ? "Model configured" : "Model not ready"}</span><HelpGuide /></div>
          <form onSubmit={submit}>
            <label htmlFor="run-url">GitHub Actions run URL</label>
            <div className="input-row"><span className="input-icon" aria-hidden="true">↗</span><input id="run-url" type="url" required maxLength={300} value={url} onChange={e => setUrl(e.target.value)} placeholder="https://github.com/owner/repo/actions/runs/123456" autoComplete="off" spellCheck={false} aria-describedby="url-hint allowance-status" disabled={loading} /><button className="primary" type="submit" disabled={!!actionPauseReason || !url.trim()}>{loading ? "Investigating…" : "Investigate run"} <span aria-hidden="true">↗</span></button></div>
            <p className="input-hint" id="url-hint">No sign-in. Public GitHub only. No code execution or writes. Results are not saved automatically; download a report to keep a copy.</p>
          </form>
          <div className="ecosystem-row"><span>SUPPORTED SIGNALS</span>{Object.values(ecosystemNames).map(name => <span className="ecosystem-tag" key={name}>{name}</span>)}</div>
          </div>
          <div className="allowance-bar">
            <div id="allowance-status" role="status" aria-live="polite">
              {allowanceError ? allowanceError : !allowance ? "Checking shared allowance..." : <>
                <strong>{allowance.remaining} of {allowance.limit} AI actions remaining today</strong>
                <span>Shared by all visitors; resets at 00:00 UTC. Admitted failures count.</span>
                {allowancePauseReason && <span>{allowancePauseReason}</span>}
              </>}
            </div>
            <button type="button" className="secondary" disabled={loading} onClick={() => void refreshAllowance()}>Refresh allowance</button>
          </div>
        </section>
        </div>

        {failure && <div role="alert" className="error-panel"><span className="error-symbol">!</span><div><h2>Investigation interrupted</h2><p>{failure.message}</p>{failure.id && <code>Request {failure.id}</code>}</div></div>}

        {loading && <section className="loading-panel" role="status" aria-live="polite">
          <span className="spinner" /><div><h2>Following the evidence</h2><p>Reading public run data and consulting the model. Tool activity appears when the response completes; this is not a live trace.</p><span className="elapsed">{elapsed}s elapsed · bounded, read-only investigation</span></div><button className="secondary" onClick={() => active.current?.abort()}>Stop waiting</button>
        </section>}

        {!result && !loading && <section className="workspace-empty" aria-label="Investigation workspace">
          <div className="empty-overview"><div className="eyebrow">THE INVESTIGATION WORKSPACE</div><h2>Less log-diving.<br />More understanding.</h2><p>Your evidence and diagnosis will appear here after a real run is investigated. Nothing here is simulated.</p><div className="empty-terminal"><span className="terminal-dot" /><code>awaiting run_url</code><span className="terminal-cursor" /></div></div>
          <div className="workflow-cards">
            {[["01", "Read the failure", "Sample failed jobs and bounded logs, never your whole repository.", "LOGS"],
              ["02", "Connect the evidence", "Inspect source at the failed commit and research the web only when context is missing.", "CONTEXT"],
              ["03", "Explain what holds up", "Cited findings, human-reviewed next steps, and explicit uncertainty.", "DIAGNOSIS"]].map(([n, title, description, tag]) =>
              <article className="workflow-card" key={n}><span className="workflow-number">{n}</span><div><span className="tiny-tag">{tag}</span><h3>{title}</h3><p>{description}</p></div><span className="card-arrow" aria-hidden="true">↗</span></article>)}
          </div>
        </section>}

        {result && <section className="results" aria-labelledby="result-title" onClick={followCitation}>
          {!!history.length && <details className="visit-history"><summary>Earlier results this visit ({history.length})</summary><p className="muted">Up to five earlier results stay in page memory only. Reloading clears them. Evidence IDs belong only to their own result.</p>{history.map((entry, i) => <button type="button" className="secondary" key={i} disabled={loading} onClick={() => { setHistory(previous => [...previous.filter((_, n) => n !== i), result].slice(-5)); setResult(entry); setFilter("all"); setResultSection("diagnosis"); }}>{actionLabels[entry.action || "investigate"]} · {entry.run.repo} #{entry.run.id}{entry.question ? ` · ${entry.question.slice(0, 80)}` : ""}</button>)}</details>}
          {result.question && <p className="comparison-note"><strong>Focus:</strong> {result.question}</p>}
          <div className="result-heading"><div><div className="eyebrow">INVESTIGATION SNAPSHOT</div><h2 id="result-title" tabIndex={-1} ref={resultHeading}>{result.run.owner}<span>/</span>{result.run.repo}</h2><p>{result.run.name} <span>·</span> Run #{result.run.id} <span>·</span> <code>{result.run.sha.slice(0, 8)}</code></p></div><div className="result-controls"><button type="button" className="secondary" aria-describedby="report-note" onClick={() => downloadReport(result)}>Download investigation report</button><a className="secondary link-button" href={result.run.url} target="_blank" rel="noreferrer">Open run ↗</a></div></div>
          <p className="report-note muted" id="report-note">Markdown download includes this result and {history.length} earlier result{history.length === 1 ? "" : "s"} still in this tab, possibly from other runs. No AI action used. Review evidence excerpts before sharing.</p>
          {reportError && <p className="report-error" role="alert">{reportError}</p>}
          <p className="result-action" id="result-tabs-start">{actionLabels[result.action || "investigate"]}</p>
          <div className="section-nav" role="tablist" aria-label="Investigation sections">
            {resultSections.map((section, index) => <button type="button" role="tab" id={`tab-${section}`} key={section}
              aria-label={section === "diagnosis" ? "Diagnosis" : section === "evidence" ? `Retrieved evidence (${result.evidence.length})` : "Continue investigation"}
              aria-controls={`panel-${section}`} aria-selected={resultSection === section} tabIndex={resultSection === section ? 0 : -1}
              onClick={() => selectResultSection(section)}
              onKeyDown={event => {
                const next = event.key === "Home" ? 0 : event.key === "End" ? resultSections.length - 1
                  : event.key === "ArrowRight" ? (index + 1) % resultSections.length
                  : event.key === "ArrowLeft" ? (index + resultSections.length - 1) % resultSections.length : -1;
                if (next < 0) return;
                event.preventDefault();
                selectResultSection(resultSections[next]);
                document.getElementById(`tab-${resultSections[next]}`)?.focus();
              }}>
              <strong>{section === "diagnosis" ? "Diagnosis" : section === "evidence" ? `Retrieved evidence (${result.evidence.length})` : "Continue investigation"}</strong>
              <span>{section === "diagnosis" ? "What we found" : section === "evidence" ? "Check the sources" : "Choose the next step"}</span>
            </button>)}
          </div>
          {result.comparison && <p className="comparison-note">Compared with <a className="source-link" href={result.comparison.url} target="_blank" rel="noreferrer">run #{result.comparison.id}</a> ({result.comparison.conclusion}), commit <code>{result.comparison.sha.slice(0, 8)}</code>. Compared job: {result.comparison.job.name} ({result.comparison.job.conclusion}).</p>}
          <div className="result-content">
            <div className="action-column" role="tabpanel" id="panel-followup" aria-labelledby="tab-followup" hidden={resultSection !== "followup"} tabIndex={0}>
              <FollowUps result={result} disabledReason={actionPauseReason} loading={loading} onAction={runAction} />
              <details className="context-details panel">
                <summary>Jobs, coverage &amp; tool activity <span className="count">{result.jobs.length} jobs · {result.steps.length} steps</span></summary>
                <div className="context-column">
              <section className="panel"><div className="panel-header"><h3>Failed jobs</h3><span className="count">{result.jobs.length} eligible</span></div>{result.jobs.length ? <ul className="job-list">{result.jobs.map(job => <li key={job.id}><span className="failure-dot">×</span><div><strong>{job.name}</strong><span>{job.conclusion.replaceAll("_", " ")}{result.coverage && (result.coverage.primary_job_id === job.id ? " · primary review" : result.coverage.reviewed_job_ids.includes(job.id) ? " · compared" : " · log not reviewed")}</span><a className="source-link" href={`https://github.com/${result.run.owner}/${result.run.repo}/actions/runs/${job.run_id}/job/${job.id}`} target="_blank" rel="noreferrer">View job on GitHub ↗</a></div></li>)}</ul> : <p className="muted inset">No failed jobs in the listed page.</p>}<div className="detected">{result.ecosystems.map(e => <span className="ecosystem-tag" key={e}>{ecosystemNames[e] || e}</span>)}</div></section>
              {result.coverage && <section className="panel"><div className="panel-header"><h3>Review coverage</h3></div><p className="muted inset">Logs reviewed: {result.coverage.reviewed_job_ids.length} of {result.coverage.listed_failed_jobs} listed failures{result.coverage.job_list_incomplete ? " (job list incomplete)" : ""}.<br />Files reviewed: {result.coverage.files.length ? result.coverage.files.join(", ") : "none"}.</p></section>}
              <section className="panel"><div className="panel-header"><h3>Tool activity</h3><span className="count">{result.steps.length}</span></div><ol className="step-list">{result.steps.map((step, i) => <li key={i}><span className={step.status === "complete" ? "step-check" : "step-warning"}>{step.status === "complete" ? "✓" : "!"}</span><div><code>{step.tool}</code><p>{step.detail}</p></div></li>)}</ol>{!result.steps.length && <p className="muted inset">No tools were needed.</p>}</section>
              <details className="scope-note"><summary>Scope &amp; limits</summary>{result.notices.map((notice, i) => <p key={i}>{notice}</p>)}</details>
                </div>
              </details>
            </div>
            <div role="tabpanel" id="panel-diagnosis" aria-labelledby="tab-diagnosis" hidden={resultSection !== "diagnosis"} tabIndex={0}>
              <section className={`panel diagnosis-panel ${result.status === "diagnosed" ? "has-diagnosis" : ""}`} aria-labelledby="diagnosis-title">
                <div className="panel-header"><h3 id="diagnosis-title">{result.status === "partial" ? "Partial investigation" : "Diagnosis"}</h3><span className="status-pill">{result.status === "diagnosed" ? "Evidence-backed hypothesis" : result.status === "partial" ? "Cause unconfirmed" : result.status === "unsupported" ? "Unsupported ecosystem" : "Insufficient evidence"}</span></div>
                {result.recovery && <p className="recovery-notice inset" role="status"><strong>Evidence recovery:</strong> retained GitHub details and pinned source can still narrow the investigation. <a className="source-link" href="#log-issues-title" onClick={showLogAvailability}>Log availability details</a>. {result.recovery.limitation}</p>}
                <div className="diagnosis-body">
                {result.status === "unsupported" ? <><h3>No supported ecosystem was identified.</h3><p>We could not identify Python/pytest, JavaScript/TypeScript/npm, .NET/dotnet, or Java/Maven in the reviewed logs and root manifests. No AI diagnosis was generated.</p></> : <p className="diagnosis-summary"><CitationText text={result.diagnosis?.summary || ""} /></p>}
                {result.action === "draft_fix" && <button type="button" className="secondary" onClick={() => selectResultSection("followup")}>{result.patch ? "Review the untested patch draft" : "Review why no patch was drafted"}</button>}
                {!!result.recovery?.next_steps?.length && <section className="recovery-next-checks inset" aria-label="Concrete next checks">
                  <h3>Concrete next checks</h3>
                  <p>Source-derived checklist, available even without AI synthesis. Nothing is executed.</p>
                  {result.recovery.next_steps.map((step, index) => <details key={index} open={index === 0}>
                    <summary>{index + 1}. {step.title}</summary>
                    <p>{step.detail}</p>
                    {step.command && <pre><code>{step.command}</code></pre>}
                    <div className="citation-row">{step.evidence_ids.map(id => <a href={`#evidence-${id}`} className="citation" key={id}>{id} ↗</a>)}</div>
                  </details>)}
                </section>}
                {result.status !== "unsupported" && <>{result.diagnosis?.findings.map((finding, i) => <article className="finding" key={i}><div className="finding-title"><span>{String(i + 1).padStart(2, "0")}</span><h3>{finding.title}</h3></div><p><CitationText text={finding.explanation} /></p><div className="citation-row">{finding.evidence_ids.map(id => <a href={`#evidence-${id}`} className="citation" key={id}>{id} ↗</a>)}</div><div className="recommendation"><span>HUMAN-REVIEWED NEXT STEP</span><p><CitationText text={finding.recommendation} /></p></div></article>)}{!!result.diagnosis?.unknowns?.length && <div className="recommendation"><h3>Still unknown</h3>{result.diagnosis.unknowns.map((unknown, i) => <p key={i}><CitationText text={unknown} /></p>)}</div>}<p className="ai-disclaimer">{result.recovery?.analysis === "facts_only" ? "Recovered GitHub facts; AI synthesis did not complete. No root cause was established." : "Model-generated reasoning. Citations are checked for valid IDs, not semantic truth. Review the evidence before changing code."}</p></>}
                </div>
              </section>
            </div>
            <div role="tabpanel" id="panel-evidence" aria-labelledby="tab-evidence" hidden={resultSection !== "evidence"} tabIndex={0}>
              <section className="panel evidence-panel" aria-labelledby="evidence-title">
                <div className="panel-header"><h3 id="evidence-title">Retrieved evidence</h3><span className="count">{result.evidence.length} excerpts</span></div>
                <p className="muted inset"><strong>Important:</strong> Citation IDs are checked, but the AI's interpretation can still be wrong. Review the evidence before changing code.</p>
                <div className="filter-bar" role="group" aria-label="Filter evidence">{["all", "log", "metadata", "file", "web"].map(kind => <button key={kind} aria-pressed={filter === kind} onClick={() => setFilter(kind)}>{kind === "all" ? "All evidence" : kind === "web" ? "Web research" : kind === "log" ? "Logs" : kind === "metadata" ? "Run details" : "Source"}</button>)}</div>
                {(filter === "metadata" || (filter === "all" && evidence.some(item => item.kind === "metadata"))) && <p className="muted inset">Retained GitHub API records, such as steps, check annotations and commit changes. Their L numbers refer to the displayed record, not original log or source-file lines. Configuration and changed files do not establish which command failed.</p>}
                {filter === "web" && <p className="muted inset">Web research brings in relevant documentation and troubleshooting guidance when more context is needed. Retrieved passages offer background, not proof of what caused this run to fail. Check the source, version and date; pages may have changed since retrieval. Web line numbers refer to the extracted text.</p>}
                {filter === "web" && result.research && <p className="muted inset"><strong>{result.research.status === "searched" ? "Search completed" : result.research.status === "not_needed" ? "Search skipped" : result.research.status === "unavailable" ? "Search unavailable" : result.research.status === "limited" ? "Research stopped" : "Web not searched"}:</strong> {result.research.reason}</p>}
                {!evidence.length && filter !== "web" && <p className="muted inset">No {filter === "all" ? "" : filter} evidence was retrieved.</p>}
                {!evidence.length && filter === "web" && !result.research && <p className="muted inset">No external source passages are available. This response did not record a research decision.</p>}
                {evidence.map((item, index) => <details className="evidence-item" key={item.id} id={`evidence-${item.id}`} open={filter !== "all" || index === 0 || undefined}><summary><span className="evidence-id">{item.id}</span><span className="evidence-name">{item.title}</span><span className="tiny-tag">{item.kind}</span><span className="expand-icon" aria-hidden="true">+</span></summary><div className="evidence-content">{item.url && <a className="source-link" href={item.url} target="_blank" rel="noreferrer">View original source ↗</a>}{item.kind === "web" && <p className="muted">Retrieved: {item.retrieved_at || "unknown"} · Publication/update estimate: {item.published_date || "unknown"}<br />{item.retrieval_method}</p>}<pre tabIndex={0}>{item.content}</pre></div></details>)}
              </section>
              {!!result.log_issues?.length && <section className="panel log-issues-panel" aria-labelledby="log-issues-title">
                <div className="panel-header"><h3 id="log-issues-title" tabIndex={-1}>Logs we could not read</h3></div>
                <div className="followup-body">
                  <details open={!result.recovery}><summary>Job-specific reasons and GitHub links</summary>
                  <p>{result.recovery ? "Other evidence was recovered above. These log retrieval problems do not identify the build failure cause." : "These are retrieval problems, not build failure causes. Check the GitHub job page; a link does not mean the logs still exist."}</p>
                  <ul>{result.log_issues.map(issue => <li key={issue.job_id}><strong>{issue.job_name}</strong><p>{issue.message}</p><a className="source-link" href={issue.url} target="_blank" rel="noreferrer">Open {issue.job_name} job and logs on GitHub ↗</a></li>)}</ul>
                  </details>
                </div>
              </section>}
            </div>
          </div>
        </section>}
        <footer><span><span className="footer-mark">⌁</span> trace <span className="muted">/ CI Failure Investigator</span></span><span>Evidence over instinct.</span></footer>
      </main>
    </div>
  );
}
