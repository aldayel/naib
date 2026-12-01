// All HTTP calls to the backend live here. Every URL is same-origin (/api, /config):
// the bundle holds no backend address, no API key and no secret.
import type {
  Config,
  CorpusStats,
  Decision,
  JudgmentDetail,
  JudgmentFacets,
  JudgmentPage,
  LawSummary,
  LawText,
  Mode,
  Role,
  RunEvent,
  RunSummary,
  RunView,
  SourceText,
  UseCase,
  UsageStats,
} from "./types";

/** Events after which the backend closes the stream. */
const TERMINAL = new Set(["paused", "completed", "awaiting_approval", "failed"]);

/** An HTTP error, with the explanation the backend sent (if any). */
export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(`${status}: ${detail}`);
    this.status = status;
    this.detail = detail;
  }
}

// The access code the user typed (empty when the backend needs none). It is kept in
// sessionStorage, so it lasts for this browser tab only. Storage can be blocked
// (private mode), hence the try/catch: the code then lives in memory until a reload.
const CODE_KEY = "naib-access-code";
let accessCode = "";

function storeCode(code: string) {
  accessCode = code;
  try {
    if (code) sessionStorage.setItem(CODE_KEY, code);
    else sessionStorage.removeItem(CODE_KEY);
  } catch {
    // storage is unavailable; the in-memory copy is enough for this page
  }
}

/** The code saved earlier in this tab, or "" when there is none. */
export function storedCode(): string {
  try {
    return sessionStorage.getItem(CODE_KEY) ?? "";
  } catch {
    return "";
  }
}

/** Send a request with the access code (if any); throw ApiError when it fails. */
async function send(url: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (accessCode) headers["Authorization"] = `Bearer ${accessCode}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(url, {
    method: body === undefined ? "GET" : "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const detail = (payload as { detail?: unknown } | null)?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : JSON.stringify(detail ?? ""));
  }
  return response;
}

async function request<T>(url: string, body?: unknown): Promise<T> {
  return (await (await send(url, body)).json()) as T;
}

export function getConfig(): Promise<Config> {
  return request<Config>("/config");
}

/** Ask the backend which role a code has. A valid code is kept; a wrong one is forgotten. */
export async function signIn(code: string): Promise<Role> {
  accessCode = code;
  try {
    const { role } = await request<{ role: Role }>("/api/session");
    storeCode(code);
    return role;
  } catch (error) {
    storeCode("");
    throw error;
  }
}

export function signOut() {
  storeCode("");
}

/** Start a run. "wait: false" makes the backend answer at once with the run id. */
export function startRun(useCase: UseCase, input: Record<string, string>, mode: Mode): Promise<{ id: string }> {
  return request("/api/runs", { use_case: useCase, input, mode, wait: false });
}

export function getRun(runId: string): Promise<RunView> {
  return request<RunView>(`/api/runs/${runId}`);
}

/** Answer the question of a paused run; the run then continues. */
export function answerQuestion(runId: string, answer: string): Promise<{ id: string }> {
  return request(`/api/runs/${runId}/answer`, { answer, wait: false });
}

/**
 * Record the lawyer's decision on the proposed memo section.
 * "text" is the new section text for "edited" and the optional note for "rejected".
 */
export function decideSection(
  runId: string,
  sectionKey: string,
  decision: Decision,
  text: string,
): Promise<{ id: string }> {
  return request(`/api/runs/${runId}/approval`, {
    section_key: sectionKey,
    decision,
    edited_text: decision === "edited" ? text : undefined,
    note: decision === "rejected" && text ? text : undefined,
    wait: false,
  });
}

/** The most recent runs, newest first (history page). */
export function listRuns(useCase?: UseCase): Promise<RunSummary[]> {
  return request<RunSummary[]>(`/api/runs?limit=100${useCase ? `&use_case=${useCase}` : ""}`);
}

export function getCorpus(): Promise<CorpusStats> {
  return request<CorpusStats>("/api/corpus");
}

export function listLaws(): Promise<LawSummary[]> {
  return request<LawSummary[]>("/api/laws");
}

export function getLaw(name: string): Promise<LawText> {
  return request<LawText>(`/api/laws/articles?name=${encodeURIComponent(name)}`);
}

/** Judgments matching a word search and filters; empty values are left out of the URL. */
export function searchJudgments(filters: Record<string, string>, offset: number): Promise<JudgmentPage> {
  const params = new URLSearchParams({ limit: "20", offset: String(offset) });
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  return request<JudgmentPage>(`/api/judgments?${params.toString()}`);
}

export function getJudgmentFacets(): Promise<JudgmentFacets> {
  return request<JudgmentFacets>("/api/judgments/facets");
}

export function getJudgment(id: number): Promise<JudgmentDetail> {
  return request<JudgmentDetail>(`/api/judgments/${id}`);
}

export function getStats(): Promise<UsageStats> {
  return request<UsageStats>("/api/stats");
}

export function getSource(runId: string, sourceId: string): Promise<SourceText> {
  return request<SourceText>(`/api/runs/${runId}/sources/${encodeURIComponent(sourceId)}`);
}

/**
 * Download the approved memo as a DOCX file. A plain link cannot send the access code,
 * so the file is fetched here and handed to the browser through a temporary link.
 */
export async function downloadExport(runId: string): Promise<void> {
  const file = await (await send(`/api/runs/${runId}/export`)).blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = `naib-memo-${runId.slice(0, 8)}.docx`;
  link.click();
  URL.revokeObjectURL(link.href);
}

/**
 * Listen to the live events of a run (Server-Sent Events). "onEvent" gets every event;
 * "onEnd" is called once, after a terminal event or when the connection drops.
 * Returns a function that stops listening.
 */
export function subscribe(runId: string, onEvent: (event: RunEvent) => void, onEnd: () => void): () => void {
  // EventSource cannot send headers, so this one route takes the code in the URL.
  const access = accessCode ? `?access=${encodeURIComponent(accessCode)}` : "";
  const stream = new EventSource(`/api/runs/${runId}/events${access}`);
  const finish = () => {
    stream.close(); // otherwise the browser reconnects and replays the stream
    onEnd();
  };
  stream.onmessage = (message) => {
    const event = JSON.parse(message.data as string) as RunEvent;
    onEvent(event);
    if (TERMINAL.has(event.type)) finish();
  };
  stream.onerror = finish;
  return () => stream.close();
}
