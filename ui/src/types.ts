// TypeScript shapes of the backend JSON. They mirror src/naib/api/routes/runs.py,
// src/naib/agent/schemas.py and src/naib/tools/base.py; keep them in step with those files.

export type UseCase = "UC-1" | "UC-2" | "UC-3";
export type Mode = "agent" | "baseline";
export type RunStatus = "running" | "paused" | "completed" | "awaiting_approval" | "failed";

export interface Config {
  evaluation_mode: boolean;
  provider: string;
  model: string;
  tool_call_budget: number;
  auth_required: boolean; // true when the backend wants an access code
}

/** What an access code allows (src/naib/api/auth.py). A student cannot draft, approve or export a memo. */
export type Role = "lawyer" | "student";

/** A citable source (a law article or a judgment section). */
export interface SourceRef {
  source_id: string;
  source_type: "law" | "judgment";
  law_name: string | null;
  article_number: number | null;
  status: string | null;
  case_number: string | null;
  year_ah: string | null;
  section: string | null;
  court: string | null;
  outcome: string | null;
}

/** A verified quote. start/end are character positions of the quote in the source text. */
export interface Citation {
  source: SourceRef;
  quote: string;
  start: number | null;
  end: number | null;
}

export interface Claim {
  text_ar: string;
  section: string | null;
  citations: Citation[];
  uncited_reason: string | null;
}

export interface Deadline {
  label_ar: string;
  due_date_hijri: string;
  due_date_gregorian: string;
}

export interface UnsupportedClaim {
  text_ar: string;
  reasons: string[];
}

/** The only answer shape that leaves the harness: every claim here passed the gate. */
export interface VerifiedAnswer {
  answer_type: string;
  label: string | null;
  summary_ar: string;
  claims: Claim[];
  deadlines: Deadline[];
  open_questions_ar: string[];
  unsupported: UnsupportedClaim[];
  disclaimer: string;
}

export interface MemoSection {
  key: string;
  title: string;
  status: "pending" | "proposed" | "approved";
  answer: VerifiedAnswer | null;
  edited_text: string | null;
}

export interface Memo {
  current: number;
  sections: MemoSection[];
}

export interface GateFailure {
  claim: number | null;
  text_ar: string;
  reasons: string[];
}

export interface GateReport {
  claims_checked: number;
  claims_passed: number;
  claims_dropped: number;
  citations_checked: number;
  citations_passed: number;
  failures: GateFailure[];
}

/** One tool call, as shown in the trace. Live events carry no "result" body. */
export interface ToolCall {
  seq: number;
  tool: string;
  args: Record<string, unknown>;
  result_count: number | null;
  error: string | null;
  latency_ms: number | null;
  // Stored calls (GET /api/runs/{id}) also carry these; live events do not.
  result?: unknown;
  result_sha256?: string;
  result_size?: number;
  tokens_in?: number;
  tokens_out?: number;
}

export interface PendingQuestion {
  question: string;
  options?: string[] | null;
}

export interface RunMeta {
  provider: string | null;
  model: string | null;
  temperature?: number | null;
  prompt_version?: string | null;
  llm_calls: number | null;
  tokens_in: number | null;
  tokens_out: number | null;
  tool_calls: number;
  latency_ms: number | null;
}

/** GET /api/runs/{id}. "result" is a VerifiedAnswer for UC-1/UC-2 and {memo} for UC-3. */
export interface RunView {
  id: string;
  use_case: UseCase;
  mode: Mode;
  status: RunStatus;
  result: VerifiedAnswer | { memo: Memo } | null;
  gate_report: { first_pass: GateReport; final: GateReport } | null;
  pending_question: PendingQuestion | null;
  error: string | null;
  trace: ToolCall[];
  meta: RunMeta;
  input?: Record<string, unknown>;
  approvals?: ApprovalEntry[];
}

/** The lawyer's decisions on one memo section, latest first in "decision" (agent/audit.py). */
export interface ApprovalEntry {
  section_key: string;
  decision: string;
  edited_text: string | null;
  history: { decision: string; note: string | null; edited_text: string | null; decided_at: string | null }[];
}

/** One Server-Sent Event of a run. Only the fields the UI reads are listed. */
export interface RunEvent {
  type: "run_started" | "resumed" | "tool_call" | "gate" | "paused" | "completed" | "awaiting_approval" | "failed";
  seq?: number;
  tool?: string;
  args?: Record<string, unknown>;
  result_count?: number | null;
  error?: string | null;
  latency_ms?: number | null;
  report?: GateReport;
}

export interface SourceText {
  source: SourceRef;
  text: string;
}

export type Decision = "approved" | "edited" | "rejected";

/** A citation the lawyer clicked, with the run it belongs to (sources are per run). */
export interface OpenCitation {
  runId: string;
  citation: Citation;
}

/** One row of GET /api/runs (src/naib/api/routes/library.py): no answer, no trace. */
export interface RunSummary {
  id: string;
  use_case: UseCase;
  mode: Mode;
  status: RunStatus;
  title: string;
  label: string | null;
  answer_type: string | null;
  tool_calls: number;
  latency_ms: number;
  created_at: string | null;
}

/** GET /api/corpus: what the tools can search. */
export interface CorpusStats {
  laws: number;
  articles: number;
  judgments: number;
  years_ah: [string, string] | null;
}

/** One row of GET /api/laws. */
export interface LawSummary {
  name: string;
  tier: string;
  status: string;
  articles: number;
  source_url: string | null;
}

/** GET /api/laws/articles?name=...: a law, article chunk by article chunk. */
export interface LawText {
  name: string;
  tier: string;
  status: string;
  source_url: string | null;
  articles: { chunk_id: string; number: number | null; label: string | null; chapter: string | null; text: string }[];
}

/** A text the home page hands to the workspace (an example from the golden set). */
export interface Preset {
  useCase: UseCase;
  text: string;
}

/** One row of GET /api/judgments. */
export interface JudgmentSummary {
  id: number;
  case_number: string;
  year_ah: string;
  court: string | null;
  city: string | null;
  circuit: string | null;
  instance: string;
  outcome: string;
  snippet: string;
}

export interface JudgmentPage {
  total: number;
  items: JudgmentSummary[];
}

/** GET /api/judgments/{id}: the pseudonymized text by section, and the laws it cites. */
export interface JudgmentDetail extends JudgmentSummary {
  sections: { section: string; text: string }[];
  citations: [string, number | null][];
}

export interface Facet {
  value: string;
  count: number;
}

export interface JudgmentFacets {
  years: Facet[];
  outcomes: Facet[];
  courts: Facet[];
}

/** GET /api/stats (src/naib/api/routes/judgments.py). */
export interface UsageStats {
  runs: number;
  by_use_case: Record<string, number>;
  by_mode: Record<string, number>;
  by_status: Record<string, number>;
  by_label: Record<string, number>;
  tools: { tool: string; calls: number; avg_latency_ms: number; errors: number }[];
  gate: Record<string, number>;
  latency: Record<string, { median_ms: number; runs: number }>;
  tokens: { in: number; out: number; llm_calls: number };
  per_day: [string, number][];
}
