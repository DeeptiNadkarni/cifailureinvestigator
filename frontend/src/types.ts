export type Evidence = { id: string; kind: "log" | "file" | "web" | "metadata"; title: string; content: string; url: string | null; retrieved_at?: string | null; published_date?: string | null; retrieval_method?: string | null };
export type InvestigationAction = "investigate" | "follow_up" | "compare_success" | "draft_fix" | "check_later";
export const actionLabels: Record<InvestigationAction, string> = {
  investigate: "Initial investigation",
  follow_up: "Investigate further",
  compare_success: "Compare with a successful run",
  draft_fix: "Draft a fix",
  check_later: "Check a later run",
};
export type ActionRequest = { run_url: string; action?: InvestigationAction; question?: string; comparison_run_url?: string };
export type Investigation = {
  action?: InvestigationAction;
  question?: string;
  status: "diagnosed" | "partial" | "insufficient_evidence" | "unsupported";
  run: { owner: string; repo: string; id: string; sha: string; name: string; url: string };
  jobs: { id: number; name: string; conclusion: string; run_id: string }[];
  ecosystems: string[];
  notices: string[];
  log_issues?: { job_id: number; job_name: string; code: string; message: string; url: string }[];
  recovery?: { reason: string; analysis: "model" | "facts_only"; limitation?: string; next_steps?: { title: string; detail: string; command?: string; evidence_ids: string[] }[] };
  research?: { status: string; reason: string };
  coverage?: { primary_job_id: number | null; reviewed_job_ids: number[]; listed_failed_jobs: number; job_list_incomplete: boolean; files: string[] };
  evidence: Evidence[];
  comparison?: { id: string; sha: string; conclusion: string; url: string; branch: string; event: string; job: { id: number; name: string; conclusion: string }; job_list_incomplete: boolean };
  patch?: { base_sha: string; diff: string; paths: string[]; caveats: string[]; validation: string } | null;
  steps: { tool: string; status: string; detail: string }[];
  diagnosis: null | {
    status: string;
    summary: string;
    unknowns?: string[];
    findings: { title: string; explanation: string; recommendation: string; evidence_ids: string[] }[];
  };
};
