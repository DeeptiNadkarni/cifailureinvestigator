import { useEffect, useRef, useState } from "react";

const glossary = [
  ["CI (continuous integration)", "Automated checks that build and test a project when changes are submitted."],
  ["Repository", "A project's code and files on GitHub, identified by owner/project."],
  ["Workflow / run / job / step", "A workflow defines automated checks. A run is one execution of it. A job is a group of tasks within that run; a step is one task, such as installing packages or running tests."],
  ["Commit / fixed-commit evidence", "A saved version of the code, identified by a SHA (a long letter-and-number ID). Trace reads files at that run's commit rather than assuming today's code is the same."],
  ["Logs / source / web research", "Logs record what a job did. Source is the repository's code or configuration. Web research is external documentation or troubleshooting guidance retrieved when needed; it may be skipped or unavailable."],
  ["Retrieved evidence / excerpt", "Passages Trace collected for this investigation. An excerpt is part of a source, not necessarily the whole file or log."],
  ["Citation / [E1] / L42", "A citation links a claim to an evidence entry. E1 means evidence item 1 in the current result; L42 means source line 42, or line 42 of a displayed API record under Run details. Neither label proves the claim is correct."],
  ["Partial investigation / Run details", "When primary logs are missing, Trace recovers available step outcomes, matched check annotations, workflow/configuration and commit changes. These narrow the next checks without proving a root cause. Changed files may not be the entire pull-request diff; an exit code does not identify a failing hook."],
  ["Diagnosis / finding / hypothesis", "Diagnosis is the overall AI explanation. A finding is one observation or explanation within it. A hypothesis is a possible explanation that still needs checking."],
  ["Still unknown / insufficient evidence", "Still unknown lists unresolved questions. Insufficient evidence means the retrieved material did not establish a useful failure explanation; it does not mean the run had no problem."],
  ["Review coverage / primary review", "Coverage shows what was inspected. The primary review is the failed job investigated first, not a guarantee that all other failures have the same cause."],
  ["Tool activity / agent", "The agent is the AI choosing what to read next using tools such as log and file readers. Tool activity records those actions after the response completes, including limitations or failed reads; it is not a live progress feed."],
  ["Patch / base commit / issue draft", "A patch is a proposed set of file edits based on a specific code version (the base commit). An issue draft is a suggested bug report. Neither is applied or posted automatically."],
  ["AI action / shared allowance / cooldown", "An investigation or AI follow-up uses one shared daily slot, including admitted failures. All visitors share the slots. Cooldown is the wait between action starts. Opening evidence, creating issue drafts and downloading reports do not consume slots."],
  ["Read-only / request ID", "Read-only means Trace does not write to your repository, execute code or rerun workflows. A request ID identifies an interrupted request when reporting an error; it is not a citation."],
];

export default function HelpGuide() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const launcher = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const search = query.trim().toLowerCase();
  const terms = glossary.filter(entry => entry.some(text => text.toLowerCase().includes(search)));

  useEffect(() => {
    if (!open || !drawer.current) return;
    const dialog = drawer.current;
    const overflow = document.body.style.overflow;
    const paddingRight = document.body.style.paddingRight;
    const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
    const bodyPadding = Number.parseFloat(getComputedStyle(document.body).paddingRight) || 0;
    dialog.showModal();
    document.body.style.paddingRight = `${bodyPadding + scrollbarWidth}px`;
    document.body.style.overflow = "hidden";
    closeButton.current?.focus({ preventScroll: true });
    return () => {
      if (dialog.open) dialog.close();
      document.body.style.overflow = overflow;
      document.body.style.paddingRight = paddingRight;
      launcher.current?.focus({ preventScroll: true });
    };
  }, [open]);

  return <>
    <button type="button" className="secondary help-launcher" ref={launcher} aria-haspopup="dialog" aria-expanded={open} aria-controls="help-dialog"
      onClick={() => { setQuery(""); setOpen(true); }}>Help &amp; glossary</button>
    <dialog className="help-drawer" id="help-dialog" aria-labelledby="help-title" ref={drawer}
      onClose={() => setOpen(false)}
      onCancel={event => { event.preventDefault(); setOpen(false); }}
      onKeyDownCapture={event => {
        if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); setOpen(false); }
      }}
      onClick={event => {
        if (event.target !== event.currentTarget) return;
        const bounds = event.currentTarget.getBoundingClientRect();
        if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) setOpen(false);
      }}>
      {open && <>
        <header className="help-header">
          <h2 id="help-title">Help &amp; glossary</h2>
          <button type="button" className="secondary" aria-label="Close help" ref={closeButton} onClick={() => setOpen(false)}>Close</button>
        </header>
        <div className="help-body">
          <section className="help-quick-start" aria-labelledby="guide-start">
            <h3 id="guide-start">Quick start</h3>
            <ol>
              <li><strong>Paste a failed run URL.</strong> On a public GitHub repository, open Actions, choose a failed workflow run and copy its main URL.</li>
              <li><strong>Select Investigate run.</strong> Trace reads evidence; it never runs your code or changes the repository.</li>
              <li><strong>Review the answer.</strong> Read Diagnosis, follow citations to Retrieved evidence, then check Still unknown before acting.</li>
            </ol>
            <p className="muted">Help is free to explore and uses no AI action.</p>
          </section>
          <details className="help-topic">
            <summary>Sample run tutorial</summary>
            <div className="help-topic-body">
              <p>Follow a real failure in <strong>pallets/click</strong>: the <strong>Tests</strong> workflow, run #46977496399, commit <code>dac83474</code>, from 2 December 2026.</p>
              <aside className="help-example" aria-label="Verified sample observations">
                <h3>What the original log shows</h3>
                <p>The <a className="source-link" href="https://github.com/pallets/click/actions/runs/46977496399/job/143808994427" target="_blank" rel="noopener noreferrer">Python 3.15 job on GitHub</a> reports 2 failed and 2,673 passed tests. Both failures are in <code>tests/test_normalization.py</code>, for the <code>option-uppercase</code> and <code>command-uppercase</code> cases.</p>
                <p>For <code>command-uppercase</code>, the test expects <code>Did you mean 'peel'?</code>, but the output contains <code>No such command 'PEEEL'.</code> without that suggestion. This is an observed mismatch, not a confirmed root cause or fix.</p>
              </aside>
              <ol>
                <li><strong>Investigate the sample.</strong> <a className="source-link" href="https://github.com/pallets/click/actions/runs/46977496399" target="_blank" rel="noopener noreferrer">Open the sample run on GitHub</a>, copy its address, then close help and paste it into GitHub Actions run URL. Select Investigate run. This starts a real investigation and uses one shared AI action.</li>
                <li><strong>Read Diagnosis.</strong> Confirm the Tests workflow and commit above. Look for an explanation of the normalization/suggestion failures, then read Still unknown. A failing test does not by itself prove which code change caused it.</li>
                <li><strong>Verify a citation.</strong> Follow a citation into Retrieved evidence and compare the excerpt with the original job link. Find the expected and actual output above; check the case label too, because option and command cases differ. Citation IDs vary between investigations. Return using Diagnosis.</li>
                <li><strong>Ask a focused follow-up.</strong> In Continue investigation, choose Investigate further and ask: <em>"Why do the uppercase option and command cases lose their suggestions? Compare expected and actual output and cite code at this run's commit."</em> Select Run: Investigate further. This uses another AI action; review the new evidence and remaining unknowns.</li>
                <li><strong>Keep a copy.</strong> Use Download investigation report beside the result heading to save the completed investigation and any retained follow-up results. Downloading uses no AI action. Review the report before sharing or changing code.</li>
              </ol>
              <p className="muted">Reference checked on 3 December 2026 against GitHub and a live Trace investigation. This tutorial is not a saved AI answer: running it reads fresh evidence, and wording, citations and coverage can differ. If GitHub later removes the logs, review Logs we could not read and the recovered evidence instead.</p>
            </div>
          </details>
          <details className="help-topic">
            <summary>Understanding results</summary>
            <div className="help-topic-body">
              <ul>
                <li><strong>Check the run and coverage.</strong> Confirm the repository and commit. In Continue investigation, open Jobs, coverage &amp; tool activity to see what was reviewed; unread jobs may have different causes.</li>
                <li><strong>A hypothesis is not a confirmed cause.</strong> Partial investigation means useful context was recovered despite missing logs. Facts-only recovery means AI synthesis did not complete.</li>
                <li><strong>Follow a citation.</strong> Labels such as [E1] open the matching source in Retrieved evidence. Check the original source link; return using Diagnosis.</li>
                <li><strong>Read the passage.</strong> L190 is a line number, not evidence item 190. Run details use displayed API-record lines, not original log lines. Marked gaps mean text was omitted.</li>
                <li><strong>Keep evidence types separate.</strong> Logs record events; configuration is not proof a command ran. Web passages provide background, not proof of this run's cause. Changed files may not be the full PR diff.</li>
                <li><strong>Read Still unknown.</strong> Citation IDs are checked, not semantic truth. Missing context is a reason to investigate further, not permission to guess.</li>
              </ul>
              <aside className="help-example" aria-label="Illustrative citation example">
                <h3>Example only - not evidence from your run</h3>
                <p><strong>Claim:</strong> "Package installation returned HTTP 504 [E1]."</p>
                <p><strong>Evidence E1:</strong> <code>L42: Download failed: HTTP 504 Gateway Timeout</code></p>
                <p>This supports a download failure, not a wrong package version or a verified fix. These example labels are not clickable citations.</p>
              </aside>
            </div>
          </details>
          <details className="help-topic">
            <summary>Available actions</summary>
            <div className="help-topic-body">
              <p><strong>Run input:</strong> use the main URL, such as <code>https://github.com/owner/repo/actions/runs/123456</code>, not a job or attempt URL. The field stays expanded after results. Python/pytest, JavaScript/TypeScript/npm, .NET and Java/Maven are supported; private repositories are not.</p>
              <p><strong>Disabled button?</strong> Read its availability message. AI actions share a daily allowance and a one-minute gap between starts. Busy/cooldown status refreshes automatically; Refresh allowance checks without clearing results or using a slot.</p>
              <p>In <strong>Continue investigation</strong>:</p>
              <ul>
                <li><strong>Investigate further:</strong> enter a focused question or choose Explore unknown, then select Run: Investigate further.</li>
                <li><strong>Compare with a successful run:</strong> supply a URL or leave it blank to find an earlier passing run. Comparisons need the same repository, workflow, branch, event and job name.</li>
                <li><strong>Draft a fix:</strong> request a small suggested edit. Patches are untested and may be declined when evidence is insufficient. Recovery without primary logs does not produce patches.</li>
                <li><strong>Create issue draft:</strong> edit, copy or download a local summary without an AI slot. Nothing is posted to GitHub.</li>
                <li><strong>Check a later run:</strong> supply a later matching run. A passing job shows recovery, not proof that a suggested fix caused it.</li>
              </ul>
              <p>AI follow-ups read fresh evidence. Up to five earlier results remain only in this tab, with separate evidence IDs. Switching tabs preserves questions and drafts; refreshing clears results and history.</p>
              <p><strong>Download investigation report</strong> beside the result heading saves a Markdown (.md) copy on your device without an AI action. It includes the current result and up to five retained earlier results, possibly other runs, with findings, completed follow-ups, unknowns, evidence and any patch drafts.</p>
              <p>The report is not a complete chronological history: unsent questions, edited issue drafts and cleared results are excluded. Download before refreshing; review excerpts before sharing. Open the file in a text editor or Markdown viewer. Trace does not save it on the server or import it back into the app.</p>
              <p>Review commands and hooks before reproducing checks in a trusted disposable checkout: repository code can execute and rewrite files. Trace never executes them or applies a patch.</p>
            </div>
          </details>
          <details className="help-topic">
            <summary>Glossary</summary>
            <div className="help-topic-body">
              <label htmlFor="glossary-search">Search glossary</label>
              <input id="glossary-search" className="help-search" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="For example: citation or workflow" aria-describedby="glossary-count" autoComplete="off" />
              <p className="muted" id="glossary-count" role="status">{terms.length} glossary term{terms.length === 1 ? "" : "s"}</p>
              {!terms.length && <p>No matches. Try a term such as citation or workflow.</p>}
              <dl>{terms.map(([term, definition]) => <div key={term}><dt>{term}</dt><dd>{definition}</dd></div>)}</dl>
            </div>
          </details>
        </div>
      </>}
    </dialog>
  </>;
}
