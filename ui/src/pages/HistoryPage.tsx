// Run history: the latest runs from GET /api/runs, filterable by use case and searchable by
// text. A row opens the stored run in the workspace (#/workspace?run=<id>).
import { useEffect, useMemo, useState } from "react";

import { listRuns } from "../api";
import { ANSWER_LABELS, label, USE_CASES } from "../labels";
import { href } from "../router";
import { describeError, type UiError } from "../run";
import type { RunStatus, RunSummary, UseCase } from "../types";
import { dateTime, seconds } from "./format";

const STATUS: Record<RunStatus, { text: string; tone: string }> = {
  completed: { text: "مكتملة", tone: "ok" },
  running: { text: "قيد التنفيذ", tone: "info" },
  paused: { text: "بانتظار المحامي", tone: "warn" },
  awaiting_approval: { text: "بانتظار الاعتماد", tone: "warn" },
  failed: { text: "فشلت", tone: "bad" },
};

const USE_CASE_LABEL: Record<string, string> = Object.fromEntries(USE_CASES.map((item) => [item.value, item.label]));

export function HistoryPage() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [filter, setFilter] = useState<UseCase | "all">("all");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<UiError | null>(null);

  useEffect(() => {
    setRuns(null);
    listRuns(filter === "all" ? undefined : filter).then(setRuns, (reason: unknown) => setError(describeError(reason)));
  }, [filter]);

  const shown = useMemo(
    () => (runs ?? []).filter((run) => !query.trim() || run.title.includes(query.trim())),
    [runs, query],
  );

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2 className="page-title">سجل المهام</h2>
          <p className="page-lead">آخر المهام المحفوظة في قاعدة البيانات. افتح أي مهمة لترى إجابتها وسجل أدواتها كما حُفظا.</p>
        </div>
      </div>
      <div className="toolbar">
        <div className="filters" role="group" aria-label="نوع المهمة">
          <button type="button" aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
            الكل
          </button>
          {USE_CASES.map((item) => (
            <button
              key={item.value}
              type="button"
              aria-pressed={filter === item.value}
              onClick={() => setFilter(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <input
          type="search"
          placeholder="ابحث في نص المهام…"
          aria-label="ابحث في نص المهام"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      {error && (
        <p className="error" role="alert">
          {error.message}
        </p>
      )}
      {runs === null && !error && <p className="status">جارٍ التحميل…</p>}
      {runs !== null && shown.length === 0 && <p className="empty">لا توجد مهام مطابقة بعد.</p>}
      {shown.length > 0 && (
        <ul className="history">
          {shown.map((run) => {
            const status = STATUS[run.status] ?? { text: run.status, tone: "info" };
            return (
              <li key={run.id}>
                <a href={href("workspace", { run: run.id })}>
                  <div className="history-main">
                    <div className="history-tags">
                      <span className="tag">{label(USE_CASE_LABEL, run.use_case)}</span>
                      {run.mode === "baseline" && <span className="tag">سير العمل الثابت</span>}
                      <span className={`pill ${status.tone}`}>{status.text}</span>
                      {run.answer_type === "not_found" && <span className="pill info">لم يُعثر في المصادر</span>}
                      {run.label && <span className="pill warn">{label(ANSWER_LABELS, run.label)}</span>}
                    </div>
                    <p className="history-title">{run.title || "—"}</p>
                  </div>
                  <dl className="history-meta">
                    <div>
                      <dt>التاريخ</dt>
                      <dd>{dateTime(run.created_at)}</dd>
                    </div>
                    <div>
                      <dt>الأدوات</dt>
                      <dd>
                        <bdi>{run.tool_calls}</bdi>
                      </dd>
                    </div>
                    <div>
                      <dt>الزمن</dt>
                      <dd>{seconds(run.latency_ms)}</dd>
                    </div>
                    <div>
                      <dt>المعرّف</dt>
                      <dd>
                        <bdi className="code">{run.id.slice(0, 8)}</bdi>
                      </dd>
                    </div>
                  </dl>
                </a>
                <a className="audit-link" href={href("audit", { run: run.id })} aria-label="سجل التدقيق لهذه المهمة">
                  التدقيق
                </a>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
