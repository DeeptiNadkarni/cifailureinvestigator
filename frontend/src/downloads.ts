import { actionLabels, type Investigation } from "./types";

export function downloadText(text: string, filename: string, type = "text/plain;charset=utf-8") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  try {
    document.body.append(anchor);
    anchor.click();
  } finally {
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

function literal(text: string): string {
  return text.replace(/[\\`*_{}\[\]()#+\-.!<>|~]/g, "\\$&");
}

function sourceUrl(value: string): string {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol)
      ? `<${url.href.replace(/[<>]/g, character => encodeURIComponent(character))}>`
      : `${literal(value)} (non-web URL; not linked)`;
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    return `${literal(value)} (invalid URL; not linked)`;
  }
}

function codeBlock(text: string, language = "text"): string {
  const longest = (text.match(/`+/g) || []).reduce((length, run) => Math.max(length, run.length), 2);
  const fence = "`".repeat(longest + 1);
  return `${fence}${language}\n${text}${text.endsWith("\n") ? "" : "\n"}${fence}`;
}

export function investigationReport(current: Investigation, history: Investigation[], exportedAt = new Date()): string {
  const entries = [current, ...history.slice(-5).reverse()];
  const sections = entries.map((result, index) => {
    const prefix = `result-${index + 1}`;
    const anchors = new Map(result.evidence.map((item, sourceIndex) => [item.id, `${prefix}-source-${sourceIndex + 1}`]));
    const citation = (id: string) => anchors.has(id) ? `[${literal(id)}](#${anchors.get(id)})` : literal(id);
    const cited = (text: string) => text.split(/(\[E[1-9]\d*\])/g).map(part =>
      /^\[E[1-9]\d*\]$/.test(part) && anchors.has(part.slice(1, -1)) ? citation(part.slice(1, -1)) : literal(part),
    ).join("");
    const references = (ids: string[]) => ids.length ? ids.map(citation).join(", ") : "None recorded.";
    return [
      `<a id="${prefix}"></a>`,
      `## Result ${index + 1} - ${index === 0 ? "Current result" : "Earlier retained result"}: ${literal(result.run.owner)}/${literal(result.run.repo)}`,
      "", `Action: ${actionLabels[result.action || "investigate"]}`,
      `Status: ${result.status}`,
      `Workflow: ${literal(result.run.name)}`,
      `Run #${literal(result.run.id)}: ${sourceUrl(result.run.url)}`,
      `Commit: ${literal(result.run.sha)}`,
      ...(result.question ? ["", "### Follow-up question / focus", literal(result.question)] : []),
      ...(result.comparison ? ["", "### Compared run", sourceUrl(result.comparison.url),
        `Commit: ${literal(result.comparison.sha)}`,
        `Outcome: ${literal(result.comparison.conclusion)}; job: ${literal(result.comparison.job.name)} (${literal(result.comparison.job.conclusion)}).`,
        "A passing comparison does not prove a suggested fix caused recovery."] : []),
      "", "### Diagnosis", result.diagnosis ? cited(result.diagnosis.summary) : "No diagnosis was generated.",
      ...(result.recovery ? ["", "### Evidence recovery", literal(result.recovery.reason),
        result.recovery.analysis === "facts_only" ? "Facts-only recovery; AI synthesis did not complete. Cause unconfirmed." : "AI-assisted recovery; cause unconfirmed.",
        ...(result.recovery.limitation ? [literal(result.recovery.limitation)] : []),
        ...(result.recovery.next_steps || []).flatMap(step => [
          "", `#### ${literal(step.title)}`, cited(step.detail),
          ...(step.command ? ["Configured command only; not proof it ran or failed. Review before executing repository code.", codeBlock(step.command)] : []),
          `Evidence: ${references(step.evidence_ids)}`,
        ])] : []),
      "", "### Findings",
      ...(result.diagnosis?.findings.length ? result.diagnosis.findings.flatMap(finding => [
        "", `#### ${literal(finding.title)}`, cited(finding.explanation),
        `Evidence: ${references(finding.evidence_ids)}`, "", "Suggested next step:", cited(finding.recommendation),
      ]) : ["No findings recorded."]),
      "", "### Still unknown",
      ...(result.diagnosis?.unknowns?.length ? result.diagnosis.unknowns.map(text => `- ${cited(text)}`) : ["Not recorded; this does not establish certainty."]),
      "", "### Retrieved evidence",
      "Citation IDs belong only to this result. Excerpts may be incomplete; metadata line numbers refer to displayed records, not original logs.",
      ...(result.evidence.length ? result.evidence.flatMap((item, sourceIndex) => [
        "", `<a id="${prefix}-source-${sourceIndex + 1}"></a>`,
        `#### ${literal(item.id)} - ${literal(item.title)}`,
        `Kind: ${item.kind}`, `Source: ${item.url ? sourceUrl(item.url) : "No source URL recorded."}`,
        ...(item.retrieved_at ? [`Retrieved: ${literal(item.retrieved_at)}`] : []),
        ...(item.published_date ? [`Publication/update estimate: ${literal(item.published_date)}`] : []),
        ...(item.retrieval_method ? [`Retrieval method: ${literal(item.retrieval_method)}`] : []),
        "", codeBlock(item.content),
      ]) : ["No evidence retrieved."]),
      ...(result.log_issues?.length ? ["", "### Logs we could not read", ...result.log_issues.flatMap(issue => [
        "", `#### ${literal(issue.job_name)}`, literal(issue.message), sourceUrl(issue.url),
      ])] : []),
      ...(result.coverage ? ["", "### Review coverage",
        `Job logs reviewed: ${result.coverage.reviewed_job_ids.length} of ${result.coverage.listed_failed_jobs} listed failures${result.coverage.job_list_incomplete ? " (job list incomplete)" : ""}.`,
        `Files reviewed: ${result.coverage.files.length ? result.coverage.files.map(literal).join(", ") : "none"}.`] : []),
      ...(result.research ? ["", "### Web research", `${literal(result.research.status)}: ${literal(result.research.reason)}`] : []),
      ...(result.steps.length ? ["", "### Tool activity", ...result.steps.map(step =>
        `- ${literal(step.tool)} (${literal(step.status)}): ${literal(step.detail)}`)] : []),
      ...(result.patch ? ["", "### Untested patch draft", `Base commit: ${literal(result.patch.base_sha)}`,
        literal(result.patch.validation), ...result.patch.caveats.map(text => `- ${literal(text)}`), codeBlock(result.patch.diff, "diff")] : []),
      ...(result.notices.length ? ["", "### Scope and limits", ...result.notices.map(text => `- ${literal(text)}`)] : []),
    ].join("\n");
  });
  return [
    "# Trace investigation report", "", `Exported: ${exportedAt.toISOString()}`,
    "", "Generated locally from results already in this browser tab; no new AI action was used.",
    `Includes ${entries.length} result(s): the current result first, then up to five retained earlier results, possibly from other runs. This is not a complete chronological history.`,
    "Unsent questions, edited issue drafts, failed requests without results, and results no longer retained are not included. Refreshing clears the in-app results; this downloaded copy remains on your device.",
    "Review source/log excerpts before sharing. AI interpretations can be wrong: citation IDs are checked, not semantic truth. No commands or patches were executed, applied or verified by this export.",
    "", ...sections.flatMap(section => [section, "", "---", ""]),
  ].join("\n");
}
