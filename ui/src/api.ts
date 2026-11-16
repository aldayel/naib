// All HTTP calls to the backend live here. Every URL is same-origin (/api, /config):
// the bundle holds no backend address, no API key and no secret.
import type { Config, Decision, Mode, RunEvent, RunView, SourceText, UseCase } from "./types";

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

async function request<T>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(url, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const detail = (payload as { detail?: unknown } | null)?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : JSON.stringify(detail ?? ""));
  }
  return (await response.json()) as T;
}

export function getConfig(): Promise<Config> {
  return request<Config>("/config");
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

export function getSource(runId: string, sourceId: string): Promise<SourceText> {
  return request<SourceText>(`/api/runs/${runId}/sources/${encodeURIComponent(sourceId)}`);
}

export function exportUrl(runId: string): string {
  return `/api/runs/${runId}/export`;
}

/**
 * Listen to the live events of a run (Server-Sent Events). "onEvent" gets every event;
 * "onEnd" is called once, after a terminal event or when the connection drops.
 * Returns a function that stops listening.
 */
export function subscribe(runId: string, onEvent: (event: RunEvent) => void, onEnd: () => void): () => void {
  const stream = new EventSource(`/api/runs/${runId}/events`);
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
