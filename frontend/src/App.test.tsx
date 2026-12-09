import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";
import type { Investigation } from "./types";
import { investigationReport } from "./downloads";

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});

const allowance = { limit: 30, used: 0, remaining: 30, resets_at: "2026-11-19T00:00:00+00:00", busy: false, retry_after_seconds: 0, token_budget_available: true };

function mockApi(result: unknown, status = 200, remaining = 30) {
  const fetcher = vi.fn((url: string, _options?: RequestInit) => Promise.resolve(
    url === "/readyz" ? Response.json({ status: "ready" }) :
      url === "/api/allowance" ? Response.json({ ...allowance, remaining, used: 30 - remaining }) :
        Response.json(result, { status }),
  ));
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}

it("switches themes without clearing input and restores the saved choice on remount", () => {
  mockApi({});
  const { unmount } = render(<App />);
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  const url = "https://github.com/org/repo/actions/runs/123";
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: url } });
  fireEvent.click(screen.getByRole("button", { name: "Switch to light theme" }));
  expect(document.documentElement).toHaveAttribute("data-theme", "light");
  expect(localStorage.getItem("trace-theme")).toBe("light");
  expect(screen.getByLabelText("GitHub Actions run URL")).toHaveValue(url);
  unmount();
  render(<App />);
  expect(document.documentElement).toHaveAttribute("data-theme", "light");
  fireEvent.click(screen.getByRole("button", { name: "Switch to dark theme" }));
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  expect(localStorage.getItem("trace-theme")).toBe("dark");
});

it("keeps theme switching available and reports when preference storage is blocked", () => {
  mockApi({});
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new DOMException("Blocked", "SecurityError"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("Blocked", "SecurityError"); });
  const warning = vi.spyOn(console, "warn").mockImplementation(() => {});
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Switch to light theme" }));
  expect(document.documentElement).toHaveAttribute("data-theme", "light");
  expect(screen.getByText(/Theme applies to this visit only/)).toBeVisible();
  expect(warning).toHaveBeenCalled();
});

it("opens compact help, filters glossary terms and restores focus without API requests", async () => {
  const fetcher = mockApi({});
  render(<App />);
  await screen.findByText("Model configured");
  const input = screen.getByLabelText("GitHub Actions run URL");
  fireEvent.change(input, { target: { value: followupResult.run.url } });
  const launcher = screen.getByRole("button", { name: "Help & glossary" });
  const overflow = document.body.style.overflow;
  const requestCount = fetcher.mock.calls.length;
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.click(launcher);
  const dialog = screen.getByRole("dialog", { name: "Help & glossary" });
  const help = within(dialog);
  expect(help.getByRole("heading", { name: "Quick start" })).toBeVisible();
  expect(help.getByRole("button", { name: "Close help" })).toHaveFocus();
  expect(document.body.style.overflow).toBe("hidden");
  for (const title of ["Sample run tutorial", "Understanding results", "Available actions", "Glossary"]) {
    expect(help.getByText(title, { selector: "summary" }).closest("details")).not.toHaveAttribute("open");
  }
  fireEvent.click(help.getByText("Sample run tutorial", { selector: "summary" }));
  const sampleLink = help.getByRole("link", { name: "Open the sample run on GitHub" });
  expect(sampleLink).toBeVisible();
  expect(sampleLink).toHaveAttribute("href", "https://github.com/pallets/click/actions/runs/46977496399");
  expect(sampleLink).toHaveAttribute("target", "_blank");
  expect(sampleLink).toHaveAttribute("rel", "noopener noreferrer");
  expect(help.getByRole("link", { name: "Python 3.15 job on GitHub" })).toHaveAttribute("href", `${sampleLink.getAttribute("href")}/job/143808994427`);
  expect(help.getByRole("complementary", { name: "Verified sample observations" })).toHaveTextContent("not a confirmed root cause or fix");
  expect(help.getByText(/This tutorial is not a saved AI answer/)).toBeVisible();
  fireEvent.click(help.getByText("Understanding results", { selector: "summary" }));
  expect(help.getByRole("complementary", { name: "Illustrative citation example" })).toBeVisible();
  expect(screen.queryByRole("link", { name: "[E1]" })).not.toBeInTheDocument();
  fireEvent.click(help.getByText("Glossary", { selector: "summary" }));
  const search = help.getByRole("searchbox", { name: "Search glossary" });
  fireEvent.change(search, { target: { value: "  CONTINUOUS integration  " } });
  expect(help.getByRole("status")).toHaveTextContent("1 glossary term");
  expect(help.getByText("CI (continuous integration)")).toBeVisible();
  expect(help.queryByText("Citation / [E1] / L42")).not.toBeInTheDocument();
  fireEvent.change(search, { target: { value: "unfindablexyz" } });
  expect(help.getByText(/No matches/)).toBeVisible();
  fireEvent.keyDown(search, { key: "Escape" });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(document.body.style.overflow).toBe(overflow);
  expect(launcher).toHaveFocus();
  expect(input).toHaveValue(followupResult.run.url);
  fireEvent.click(launcher);
  expect(screen.getByText("Glossary", { selector: "summary" }).closest("details")).not.toHaveAttribute("open");
  expect(screen.getByLabelText("Search glossary")).toHaveValue("");
  fireEvent.click(screen.getByRole("button", { name: "Close help" }));
  expect(fetcher).toHaveBeenCalledTimes(requestCount);
});

it("keeps the result, follow-up question and editable issue draft when help closes", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fireEvent.change(screen.getByLabelText("Follow-up question"), { target: { value: "Keep my question" } });
  fireEvent.click(screen.getByRole("button", { name: "Create issue draft (no AI slot)" }));
  fireEvent.change(screen.getByLabelText("Editable issue draft"), { target: { value: "Keep my reviewed draft" } });
  const requestCount = fetcher.mock.calls.length;
  fireEvent.click(screen.getByRole("button", { name: "Help & glossary" }));
  fireEvent.click(screen.getByText("Sample run tutorial", { selector: "summary" }));
  fireEvent.click(screen.getByRole("button", { name: "Close help" }));
  expect(screen.getByLabelText("Follow-up question")).toHaveValue("Keep my question");
  expect(screen.getByLabelText("Editable issue draft")).toHaveValue("Keep my reviewed draft");
  expect(screen.getByRole("tab", { name: "Continue investigation" })).toHaveAttribute("aria-selected", "true");
  expect(fetcher).toHaveBeenCalledTimes(requestCount);
});

it("dismisses help only for outside clicks and releases its scroll lock on unmount", async () => {
  mockApi({});
  const overflow = document.body.style.overflow;
  const paddingRight = document.body.style.paddingRight;
  const { unmount } = render(<App />);
  await screen.findByText("Model configured");
  const launcher = screen.getByRole("button", { name: "Help & glossary" });
  fireEvent.click(launcher);
  const dialog = screen.getByRole("dialog");
  fireEvent.click(screen.getByRole("heading", { name: "Quick start" }));
  expect(dialog).toHaveAttribute("open");
  fireEvent.click(dialog, { clientX: -1, clientY: -1 });
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(document.body.style.overflow).toBe(overflow);
  expect(document.body.style.paddingRight).toBe(paddingRight);
  fireEvent.click(launcher);
  fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  fireEvent.click(launcher);
  expect(document.body.style.overflow).toBe("hidden");
  unmount();
  expect(document.body.style.overflow).toBe(overflow);
  expect(document.body.style.paddingRight).toBe(paddingRight);
});

it("keeps an honest empty state and submits only the supplied run URL", async () => {
  const fetcher = mockApi({ error: { code: "model_unconfigured", message: "Configure the model first.", request_id: "request-1" } }, 503);
  render(<App />);
  expect(screen.getByText(/Nothing here is simulated/)).toBeInTheDocument();
  await screen.findByText("Model configured");
  await screen.findByText("30 of 30 AI actions remaining today");
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: "https://github.com/org/repo/actions/runs/123" } });
  fireEvent.click(screen.getByRole("button", { name: /Investigate run/ }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Configure the model first.");
  expect(fetcher.mock.calls.find(([url]) => url === "/api/investigate")?.[1]?.body).toBe('{"run_url":"https://github.com/org/repo/actions/runs/123"}');
  expect(screen.getByText("Request request-1")).toBeInTheDocument();
});

it("renders unsupported output with scope warnings collapsed until requested", async () => {
  mockApi({
      status: "unsupported", run: { owner: "org", repo: "repo", id: "1", name: "CI", sha: "a".repeat(40), url: "https://github.com/org/repo/actions/runs/1" },
      jobs: [], ecosystems: [], evidence: [], steps: [], diagnosis: null,
      notices: ["Some logs were unavailable for this review."],
  });
  render(<App />);
  await screen.findByText("Model configured");
  await screen.findByText("30 of 30 AI actions remaining today");
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: "https://github.com/org/repo/actions/runs/1" } });
  fireEvent.click(screen.getByRole("button", { name: /Investigate run/ }));
  await waitFor(() => expect(screen.getByText("Unsupported ecosystem")).toBeInTheDocument());
  expect(screen.getByText(/No AI diagnosis was generated/)).toBeInTheDocument();
  expect(screen.queryByText("Evidence-backed hypothesis")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: /^Retrieved evidence/ }));
  expect(within(screen.getByRole("region", { name: "Retrieved evidence" })).getByText(/Citation IDs are checked, but the AI's interpretation can still be wrong/)).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Web research" }));
  expect(screen.getByText(/Web research brings in relevant documentation/)).toBeVisible();
  expect(screen.getByText(/Retrieved passages offer background, not proof/)).not.toHaveTextContent(/Tavily/i);
  fireEvent.click(screen.getByRole("button", { name: "All evidence" }));
  expect(screen.queryByText(/Web research brings in relevant documentation/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("tab", { name: "Continue investigation" }));
  fireEvent.click(screen.getByText("Jobs, coverage & tool activity", { selector: "summary" }));
  const summary = screen.getByText("Scope & limits");
  const warning = screen.getByText("Some logs were unavailable for this review.");
  expect(summary.closest("details")).not.toHaveAttribute("open");
  expect(warning).not.toBeVisible();
  fireEvent.click(summary);
  expect(summary.closest("details")).toHaveAttribute("open");
  expect(warning).toBeVisible();
  fireEvent.click(summary);
  expect(warning).not.toBeVisible();
});

it("disables anonymous investigations when the shared daily allowance is exhausted", async () => {
  const fetcher = mockApi({}, 200, 0);
  render(<App />);
  await screen.findByText("0 of 30 AI actions remaining today");
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: "https://github.com/org/repo/actions/runs/1" } });
  expect(screen.getByRole("button", { name: /Investigate run/ })).toBeDisabled();
  expect(screen.getByText(/Daily allowance exhausted/)).toBeInTheDocument();
  expect(fetcher.mock.calls.some(([url]) => url === "/api/investigate")).toBe(false);
});

it.each([
  ["not_needed", "Search skipped", "The interpreter download failure is already visible."],
  ["unavailable", "Search unavailable", "Provider quota exhausted."],
  ["limited", "Research stopped", "Tools were exhausted before research."],
])("shows %s research reasons, reviewed jobs and unresolved questions", async (status, label, reason) => {
  mockApi({
    status: "diagnosed", run: { owner: "org", repo: "repo", id: "1", name: "CI", sha: "a".repeat(40), url: "https://github.com/org/repo/actions/runs/1" },
    jobs: [{ id: 12, name: "Linux", conclusion: "failure", run_id: "1" }, { id: 13, name: "Mac", conclusion: "failure", run_id: "1" }],
    ecosystems: ["python"], evidence: [], steps: [], notices: [],
    coverage: { primary_job_id: 12, reviewed_job_ids: [12], listed_failed_jobs: 2, job_list_incomplete: false, files: ["pyproject.toml"] },
    research: { status, reason },
    diagnosis: { status: "diagnosed", summary: "Python download returned HTTP 504.", findings: [], unknowns: ["The upstream timeout cause is unknown."] },
  });
  render(<App />);
  await screen.findByText("Model configured");
  await screen.findByText("30 of 30 AI actions remaining today");
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: "https://github.com/org/repo/actions/runs/1" } });
  fireEvent.click(screen.getByRole("button", { name: /Investigate run/ }));
  await screen.findByText("Still unknown");
  expect(screen.getByText("The upstream timeout cause is unknown.")).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Continue investigation" }));
  fireEvent.click(screen.getByText("Jobs, coverage & tool activity", { selector: "summary" }));
  expect(screen.getByText(/^failure · primary review$/)).toBeVisible();
  expect(screen.getByText(/log not reviewed/)).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: /^Retrieved evidence/ }));
  fireEvent.click(screen.getByRole("button", { name: "Web research" }));
  expect(screen.getByText(`${label}:`)).toBeVisible();
  expect(screen.getByText(reason, { exact: false })).toBeVisible();
  expect(screen.queryByText("No web evidence was retrieved.")).not.toBeInTheDocument();
});

it("fails closed when the shared allowance cannot be read", async () => {
  vi.stubGlobal("fetch", vi.fn((url: string) => Promise.resolve(Response.json({}, { status: url === "/readyz" ? 200 : 503 }))));
  render(<App />);
  expect(await screen.findByText(/Shared allowance unavailable/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: "https://github.com/org/repo/actions/runs/1" } });
  expect(screen.getByRole("button", { name: /Investigate run/ })).toBeDisabled();
});

const followupResult: Investigation = {
  action: "investigate", status: "diagnosed",
  run: { owner: "org", repo: "repo", id: "1", name: "CI", sha: "a".repeat(40), url: "https://github.com/org/repo/actions/runs/1" },
  jobs: [], ecosystems: ["python"], steps: [], notices: [],
  evidence: [{ id: "E1", kind: "log", title: "Test log", content: "Import failed.", url: "https://github.com/org/repo/actions/runs/1/job/12" }],
  diagnosis: { status: "diagnosed", summary: "Import failed [E1].", findings: [
    { title: "Missing package", explanation: "The package was missing.", recommendation: "Inspect installation.", evidence_ids: ["E1"] },
  ], unknowns: ["Which install step is missing?"] },
};

it("shows missing-log reasons with direct job links even when no evidence was retrieved", async () => {
  mockApi({ ...followupResult, status: "insufficient_evidence", evidence: [],
    jobs: [{ id: 12, name: "Windows", conclusion: "failure", run_id: "1" }],
    diagnosis: { status: "insufficient_evidence", summary: "No AI diagnosis was generated.", findings: [] },
    log_issues: [{ job_id: 12, job_name: "Windows", code: "logs_gone",
      message: "GitHub no longer provides these logs; they may have expired or been deleted. (GitHub HTTP 410.)",
      url: "https://github.com/org/repo/actions/runs/1/job/12" }],
  });
  await showFollowupResult();
  fireEvent.click(screen.getByRole("tab", { name: /^Retrieved evidence/ }));
  const issues = within(screen.getByRole("region", { name: "Logs we could not read" }));
  expect(issues.getByText(/GitHub HTTP 410/)).toBeVisible();
  expect(issues.getByRole("link", { name: /Open Windows job and logs/ })).toHaveAttribute("href", "https://github.com/org/repo/actions/runs/1/job/12");
  expect(screen.getByText(/No evidence was retrieved/)).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Continue investigation" }));
  fireEvent.click(screen.getByText("Jobs, coverage & tool activity", { selector: "summary" }));
  expect(screen.getByRole("link", { name: /View job on GitHub/ })).toHaveAttribute("href", "https://github.com/org/repo/actions/runs/1/job/12");
});

it.each(["model", "facts_only"] as const)("presents %s recovery as partial findings with run-detail citations, not a confirmed diagnosis", async analysis => {
  mockApi({
    ...followupResult, status: "partial",
    recovery: { reason: "Primary logs unavailable.", analysis,
      next_steps: [{ title: "Review a configured workflow command", detail: "Review first; use a trusted disposable checkout.", command: "uv run pre-commit run --all-files", evidence_ids: ["E1"] }],
      ...(analysis === "facts_only" ? { limitation: "AI synthesis did not complete (model_budget). Showing recovered facts." } : {}) },
    diagnosis: { status: "partial", summary: "A failure is recorded [E1]; the failing hook remains unknown.", findings: [
      { title: "Retained failure annotation", explanation: "The annotation only records exit code 1.", evidence_ids: ["E1"], recommendation: "Inspect the pinned workflow and hook configuration." },
    ] },
    evidence: [{ id: "E1", kind: "metadata", title: "Retained check output", content: 'L1: {"message":"Process completed with exit code 1."}', url: followupResult.run.url }],
    log_issues: [{ job_id: 12, job_name: "main", code: "logs_gone", message: "GitHub HTTP 410.", url: `${followupResult.run.url}/job/12` }],
  });
  await showFollowupResult("diagnosis");
  const partial = within(screen.getByRole("region", { name: "Partial investigation" }));
  expect(partial.getByText("Cause unconfirmed")).toBeVisible();
  expect(partial.getByText(/Evidence recovery/)).toBeVisible();
  const nextChecks = within(partial.getByRole("region", { name: "Concrete next checks" }));
  expect(nextChecks.getByText("uv run pre-commit run --all-files")).toBeVisible();
  expect(nextChecks.getByText(/Nothing is executed/)).toBeVisible();
  expect(screen.queryByText("Evidence-backed hypothesis", { exact: true })).not.toBeInTheDocument();
  if (analysis === "facts_only") {
    expect(partial.getByText(/AI synthesis did not complete \(model_budget\)/)).toBeVisible();
    expect(partial.getByText(/Recovered GitHub facts; AI synthesis did not complete/)).toBeVisible();
    expect(partial.queryByText(/^Model-generated reasoning/)).not.toBeInTheDocument();
  }
  fireEvent.click(screen.getByRole("tab", { name: /^Retrieved evidence/ }));
  fireEvent.click(screen.getByRole("button", { name: "Run details" }));
  expect(screen.getByText(/Their L numbers refer to the displayed record/)).toBeVisible();
  expect(screen.getByText(/Process completed with exit code 1/)).toBeVisible();
  const entry = document.getElementById("evidence-E1");
  if (!entry) throw new Error("Expected the retained check evidence entry.");
  entry.scrollIntoView = vi.fn();
  fireEvent.click(screen.getByRole("tab", { name: "Diagnosis" }));
  fireEvent.click(partial.getByRole("link", { name: "[E1]" }));
  await waitFor(() => expect(document.getElementById("evidence-E1")).toHaveAttribute("open"));
  expect(screen.getByText(/Their L numbers refer to the displayed record/)).toBeVisible();
  const issues = within(screen.getByRole("region", { name: "Logs we could not read" }));
  expect(issues.getByText("GitHub HTTP 410.")).not.toBeVisible();
  fireEvent.click(issues.getByText("Job-specific reasons and GitHub links"));
  expect(issues.getByRole("link", { name: /Open main job/ })).toHaveAttribute("href", `${followupResult.run.url}/job/12`);
  fireEvent.click(screen.getByRole("tab", { name: "Diagnosis" }));
  const logHeading = document.getElementById("log-issues-title");
  if (!logHeading) throw new Error("Expected log availability heading.");
  logHeading.scrollIntoView = vi.fn();
  fireEvent.click(partial.getByRole("link", { name: "Log availability details" }));
  await waitFor(() => expect(logHeading).toHaveFocus());
  expect(screen.getByRole("tab", { name: /^Retrieved evidence/ })).toHaveAttribute("aria-selected", "true");
  expect(issues.getByText("GitHub HTTP 410.")).toBeVisible();
});

async function showFollowupResult(section: "diagnosis" | "followup" = "followup") {
  render(<App />);
  await screen.findByText("Model configured");
  await screen.findByText("30 of 30 AI actions remaining today");
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: followupResult.run.url } });
  fireEvent.click(screen.getByRole("button", { name: /Investigate run/ }));
  await screen.findByRole("tab", { name: "Diagnosis" });
  if (section === "followup") fireEvent.click(screen.getByRole("tab", { name: "Continue investigation" }));
}

it("switches real result tabs without submitting or losing the follow-up question", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult("diagnosis");
  const input = screen.getByLabelText("GitHub Actions run URL");
  expect(input).toBeVisible();
  expect(screen.getByRole("button", { name: "Investigate run" })).toBeVisible();
  const diagnosis = screen.getByRole("tab", { name: "Diagnosis" });
  const sources = screen.getByRole("tab", { name: "Retrieved evidence (1)" });
  const followup = screen.getByRole("tab", { name: "Continue investigation" });
  expect(diagnosis).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("heading", { name: "Missing package" })).toBeVisible();
  expect(screen.getAllByRole("tabpanel")).toHaveLength(1);
  expect(screen.queryByRole("button", { name: "Run: Investigate further" })).not.toBeInTheDocument();
  fireEvent.click(sources);
  expect(sources).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("region", { name: "Retrieved evidence" })).toBeVisible();
  expect(screen.getByText("Import failed.")).toBeVisible();
  expect(screen.queryByRole("heading", { name: "Missing package" })).not.toBeInTheDocument();
  fireEvent.click(followup);
  expect(screen.getByRole("group", { name: "Follow-up actions" })).toBeVisible();
  expect(screen.getByText("Jobs, coverage & tool activity", { selector: "summary" }).closest("details")).not.toHaveAttribute("open");
  expect(screen.getByRole("button", { name: "Refresh allowance" })).toBeVisible();
  fireEvent.change(screen.getByLabelText("Follow-up question"), { target: { value: "Inspect the install step." } });
  fireEvent.click(diagnosis);
  fireEvent.click(followup);
  expect(screen.getByLabelText("Follow-up question")).toHaveValue("Inspect the install step.");
  expect(input).toBeVisible();
  expect(input).toHaveValue(followupResult.run.url);
  expect(screen.getByLabelText("Follow-up question")).toHaveValue("Inspect the install step.");
  expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
});

it("supports keyboard tab navigation and opens cited evidence from another tab", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult("diagnosis");
  const diagnosis = screen.getByRole("tab", { name: "Diagnosis" });
  const sources = screen.getByRole("tab", { name: /^Retrieved evidence/ });
  const followup = screen.getByRole("tab", { name: "Continue investigation" });
  fireEvent.keyDown(diagnosis, { key: "ArrowRight" });
  expect(sources).toHaveFocus();
  expect(sources).toHaveAttribute("aria-selected", "true");
  fireEvent.keyDown(sources, { key: "End" });
  expect(followup).toHaveFocus();
  fireEvent.keyDown(followup, { key: "ArrowRight" });
  expect(diagnosis).toHaveFocus();
  fireEvent.keyDown(diagnosis, { key: "ArrowLeft" });
  expect(followup).toHaveFocus();
  fireEvent.keyDown(followup, { key: "Home" });
  expect(diagnosis).toHaveFocus();
  const entry = document.getElementById("evidence-E1");
  if (!entry) throw new Error("Expected cited evidence.");
  entry.scrollIntoView = vi.fn();
  fireEvent.click(screen.getByRole("link", { name: "[E1]" }));
  await waitFor(() => expect(entry.querySelector("summary")).toHaveFocus());
  expect(sources).toHaveAttribute("aria-selected", "true");
  expect(entry).toHaveAttribute("open");
  expect(entry).toBeVisible();
  expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
});

it.each([
  ["follow_up", "Investigate further", { question: "Investigate this unresolved question: Which install step is missing?" }],
  ["compare_success", "Compare with a successful run", {}],
  ["draft_fix", "Draft a fix", { question: "" }],
  ["check_later", "Check a later run", { comparison_run_url: "https://github.com/org/repo/actions/runs/2" }],
])("submits %s as a new scoped action and preserves visit history", async (action, label, fields) => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fireEvent.click(screen.getByRole("button", { name: label }));
  if (action === "follow_up") fireEvent.click(screen.getByRole("button", { name: "Explore unknown 1" }));
  if (action === "check_later") fireEvent.change(screen.getByLabelText("Later run URL"), { target: { value: "https://github.com/org/repo/actions/runs/2" } });
  const button = screen.getByRole("button", { name: `Run: ${label}` });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  await screen.findByText("Earlier results this visit (1)");
  expect(screen.getByRole("tab", { name: "Diagnosis" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByLabelText("GitHub Actions run URL")).toBeVisible();
  expect(screen.getByLabelText("GitHub Actions run URL")).toHaveValue(followupResult.run.url);
  const calls = fetcher.mock.calls.filter(([url]) => url === "/api/investigate");
  expect(calls).toHaveLength(2);
  expect(calls[1][1]?.body).toBe(JSON.stringify({ run_url: followupResult.run.url, action, ...fields }));
});

it("prepares an editable issue draft with evidence links without another AI request", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fireEvent.click(screen.getByRole("button", { name: "Create issue draft (no AI slot)" }));
  const draft = screen.getByLabelText<HTMLTextAreaElement>("Editable issue draft");
  expect(draft.value).toContain("https://github.com/org/repo/actions/runs/1/job/12");
  expect(draft.value).toContain("Which install step is missing?");
  fireEvent.change(draft, { target: { value: "Reviewed issue draft" } });
  expect(draft).toHaveValue("Reviewed issue draft");
  fireEvent.click(screen.getByRole("tab", { name: "Diagnosis" }));
  fireEvent.click(screen.getByRole("tab", { name: "Continue investigation" }));
  expect(screen.getByLabelText("Editable issue draft")).toHaveValue("Reviewed issue draft");
  expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
});

it("retains the current diagnosis when a follow-up fails", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fetcher.mockImplementation((url: string) => Promise.resolve(url === "/api/investigate"
    ? Response.json({ error: { message: "No comparable retained job log." } }, { status: 422 })
    : Response.json(allowance)));
  fireEvent.click(screen.getByRole("button", { name: "Compare with a successful run" }));
  const button = screen.getByRole("button", { name: "Run: Compare with a successful run" });
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  expect(await screen.findByRole("alert")).toHaveTextContent("No comparable retained job log.");
  fireEvent.click(screen.getByRole("tab", { name: "Diagnosis" }));
  expect(screen.getByRole("heading", { name: "Missing package" })).toBeVisible();
});

it("rechecks cooldown and busy status before unlocking a populated follow-up", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  vi.useFakeTimers();
  let state: "cooldown" | "busy" | "available" = "cooldown";
  fetcher.mockImplementation((url: string) => Promise.resolve(url === "/api/allowance"
    ? Response.json({ ...allowance, busy: state === "busy", retry_after_seconds: state === "cooldown" ? 1 : 0 })
    : Response.json(followupResult)));
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Refresh allowance" })); });
  fireEvent.click(screen.getByRole("button", { name: "Explore unknown 1" }));
  const button = screen.getByRole("button", { name: "Run: Investigate further" });
  expect(screen.getByLabelText("Follow-up question")).not.toHaveValue("");
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription(/Waiting for the shared cooldown/);
  state = "busy";
  await act(async () => { await vi.advanceTimersByTimeAsync(1000); });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription(/Another AI action is running/);
  state = "available";
  await act(async () => { await vi.advanceTimersByTimeAsync(4999); });
  expect(button).toBeDisabled();
  await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  expect(button).toBeEnabled();
  expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
});

it("recovers a populated follow-up after repeated allowance fetch failures", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  vi.useFakeTimers();
  let unavailable = true;
  fetcher.mockImplementation((url: string) => Promise.resolve(url === "/api/allowance"
    ? Response.json(unavailable ? {} : allowance, { status: unavailable ? 503 : 200 })
    : Response.json(followupResult)));
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Refresh allowance" })); });
  fireEvent.click(screen.getByRole("button", { name: "Explore unknown 1" }));
  const button = screen.getByRole("button", { name: "Run: Investigate further" });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription(/Shared allowance unavailable/);
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  expect(button).toBeDisabled();
  unavailable = false;
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  expect(button).toBeEnabled();
  expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
});

it("times out stalled allowance reads and recovers without submitting an AI action", async () => {
  vi.useFakeTimers();
  let stalled = true;
  const fetcher = vi.fn((url: string, options?: RequestInit): Promise<Response> => {
    if (url === "/api/allowance" && stalled) return new Promise((_resolve, reject) => {
      options?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
    });
    return Promise.resolve(Response.json(url === "/api/allowance" ? allowance : { status: "ready" }));
  });
  vi.stubGlobal("fetch", fetcher);
  await act(async () => { render(<App />); });
  fireEvent.change(screen.getByLabelText("GitHub Actions run URL"), { target: { value: followupResult.run.url } });
  const button = screen.getByRole("button", { name: /Investigate run/ });
  await act(async () => { await vi.advanceTimersByTimeAsync(14_999); });
  expect(button).toBeDisabled();
  expect(screen.queryByText(/Shared allowance unavailable/)).not.toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  expect(screen.getByText(/Shared allowance unavailable/)).toBeVisible();
  stalled = false;
  await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
  expect(button).toBeEnabled();
  expect(fetcher.mock.calls.some(([url]) => url === "/api/investigate")).toBe(false);
});

it("shows a proposed patch with its fixed base commit and untested warning", async () => {
  mockApi({ ...followupResult, action: "draft_fix", patch: {
    base_sha: "a".repeat(40), paths: ["pyproject.toml"], diff: "--- a/pyproject.toml\n+++ b/pyproject.toml\n@@ -1 +1 @@\n-old\n+new\n",
    caveats: ["Review before applying."], validation: "Not executed, tested, applied or verified as a fix.",
  } });
  await showFollowupResult();
  expect(screen.getByRole("heading", { name: "Untested patch draft" })).toBeVisible();
  expect(screen.getByText(/Not executed, tested, applied/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Download patch draft" })).toBeEnabled();
});

it("clearly reports when the fix-draft action returned no justified edit", async () => {
  mockApi({ ...followupResult, action: "draft_fix", patch: null });
  await showFollowupResult();
  expect(screen.getByText("No patch was drafted.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Download patch draft" })).not.toBeInTheDocument();
});

it("exports an issue draft as a local text download and releases its blob URL", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fireEvent.click(screen.getByRole("button", { name: "Create issue draft (no AI slot)" }));
  const createObjectURL = vi.fn(() => "blob:ui-only-draft");
  const revokeObjectURL = vi.fn();
  const OriginalURL = URL;
  vi.stubGlobal("URL", class extends OriginalURL {
    static createObjectURL = createObjectURL;
    static revokeObjectURL = revokeObjectURL;
  });
  let filename = "";
  let href = "";
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    filename = this.download;
    href = this.href;
  });
  vi.useFakeTimers();
  try {
    fireEvent.click(screen.getByRole("button", { name: "Download issue draft" }));
    expect(filename).toBe("ci-issue-1.md");
    expect(href).toBe("blob:ui-only-draft");
    expect(createObjectURL).toHaveBeenCalledWith(expect.any(Blob));
    vi.runOnlyPendingTimers();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:ui-only-draft");
    expect(fetcher.mock.calls.filter(([url]) => url === "/api/investigate")).toHaveLength(1);
  } finally {
    vi.useRealTimers();
  }
});

it("exports result-scoped citations, follow-ups, recovery details and literal evidence in Markdown", () => {
  const current: Investigation = {
    ...followupResult, action: "follow_up", status: "partial", question: "Which hook failed?",
    diagnosis: { status: "partial", summary: "Current answer [E1] <script>unsafe</script>.",
      findings: followupResult.diagnosis!.findings, unknowns: ["Which check failed [E1]?"] },
    evidence: [{ id: "E1", kind: "metadata", title: "Current source", content: "L1: exit 1\n```\n<script>literal source</script>", url: null }],
    recovery: { reason: "Primary logs unavailable.", analysis: "facts_only",
      next_steps: [{ title: "Review command", detail: "Not proof it ran [E1].", command: "review-only", evidence_ids: ["E1"] }] },
    log_issues: [{ job_id: 12, job_name: "Linux", code: "logs_gone", message: "Logs unavailable", url: `${followupResult.run.url}/job/12` }],
    patch: { base_sha: "b".repeat(40), paths: ["file.txt"], diff: "-old\n+new", caveats: ["Review first"], validation: "Untested" },
  };
  const report = investigationReport(current, [followupResult], new Date("2026-12-02T00:00:00Z"));
  expect(report).toContain("Current answer [E1](#result-1-source-1)");
  expect(report).toContain("Import failed [E1](#result-2-source-1)");
  expect(report).toContain('<a id="result-1-source-1"></a>');
  expect(report).toContain('<a id="result-2-source-1"></a>');
  expect(report).toContain("\\<script\\>unsafe\\</script\\>");
  expect(report).toContain("````text\nL1: exit 1\n```\n<script>literal source</script>\n````");
  expect(report).toContain("Which hook failed?");
  expect(report).toContain("Which check failed [E1](#result-1-source-1)?");
  expect(report).toContain("Facts-only recovery; AI synthesis did not complete. Cause unconfirmed.");
  expect(report).toContain("review-only");
  expect(report).toContain(`<${followupResult.run.url}/job/12>`);
  expect(report).toContain("### Untested patch draft");
  expect(report).toContain("b".repeat(40));
});

it("limits reports to available history and handles results without a diagnosis or evidence", () => {
  const history = Array.from({ length: 7 }, (_, index) => ({
    ...followupResult, run: { ...followupResult.run, name: `retained-workflow-${index}` },
  }));
  const report = investigationReport({ ...followupResult, status: "unsupported", diagnosis: null, evidence: [] }, history);
  expect(report.match(/^## Result \d/gm)).toHaveLength(6);
  expect(report).not.toContain("retained\\-workflow\\-0");
  expect(report).not.toContain("retained\\-workflow\\-1");
  expect(report).toContain("retained\\-workflow\\-2");
  expect(report).toContain("No diagnosis was generated.");
  expect(report).toContain("No evidence retrieved.");
  expect(report).toContain("not a complete chronological history");
});

it("downloads the current and retained results locally even when the AI allowance is exhausted", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult();
  fireEvent.click(screen.getByRole("button", { name: "Explore unknown 1" }));
  fireEvent.click(screen.getByRole("button", { name: "Run: Investigate further" }));
  await screen.findByText("Earlier results this visit (1)");
  fetcher.mockImplementation((url: string) => Promise.resolve(Response.json(url === "/api/allowance"
    ? { ...allowance, remaining: 0 } : followupResult)));
  fireEvent.click(screen.getByRole("button", { name: "Refresh allowance" }));
  await screen.findByText("0 of 30 AI actions remaining today");
  let contents = "";
  const OriginalBlob = Blob;
  vi.stubGlobal("Blob", class extends OriginalBlob {
    constructor(parts: BlobPart[], options?: BlobPropertyBag) {
      super(parts, options);
      contents = String(parts[0]);
    }
  });
  const createObjectURL = vi.fn((_blob: Blob) => "blob:report");
  const revokeObjectURL = vi.fn();
  const OriginalURL = URL;
  vi.stubGlobal("URL", class extends OriginalURL {
    static createObjectURL = createObjectURL;
    static revokeObjectURL = revokeObjectURL;
  });
  let filename = "";
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    filename = this.download;
  });
  const requestCount = fetcher.mock.calls.length;
  vi.useFakeTimers();
  fireEvent.click(screen.getByRole("button", { name: "Download investigation report" }));
  expect(filename).toBe("ci-investigation-1.md");
  expect(createObjectURL.mock.calls[0][0].type).toBe("text/markdown;charset=utf-8");
  expect(contents).toContain("Includes 2 result(s)");
  expect(contents).toContain("#result-1-source-1");
  expect(contents).toContain("#result-2-source-1");
  expect(fetcher).toHaveBeenCalledTimes(requestCount);
  expect(screen.getByRole("tab", { name: "Diagnosis" })).toHaveAttribute("aria-selected", "true");
  vi.runOnlyPendingTimers();
  expect(revokeObjectURL).toHaveBeenCalledWith("blob:report");
});

it("surfaces report download failures, cleans temporary links and allows retry", async () => {
  const fetcher = mockApi(followupResult);
  await showFollowupResult("diagnosis");
  const warning = vi.spyOn(console, "warn").mockImplementation(() => {});
  const revokeObjectURL = vi.fn();
  const OriginalURL = URL;
  vi.stubGlobal("URL", class extends OriginalURL {
    static createObjectURL = vi.fn(() => "blob:report-retry");
    static revokeObjectURL = revokeObjectURL;
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementationOnce(() => { throw new Error("Download blocked"); })
    .mockImplementation(() => {});
  const requestCount = fetcher.mock.calls.length;
  vi.useFakeTimers();
  const download = screen.getByRole("button", { name: "Download investigation report" });
  fireEvent.click(download);
  expect(screen.getByRole("alert")).toHaveTextContent("Report download could not start. Please try again.");
  expect(warning).toHaveBeenCalled();
  expect(document.querySelector("a[download]")).toBeNull();
  vi.runOnlyPendingTimers();
  expect(revokeObjectURL).toHaveBeenCalledWith("blob:report-retry");
  fireEvent.click(download);
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(fetcher).toHaveBeenCalledTimes(requestCount);
  vi.runOnlyPendingTimers();
});
