// The audit of one run (#/audit?run=<id>): everything the audit trail stored about it.
// A timeline of the tool calls (time and tokens per step, full arguments and results), the
// citation gate before and after the repair round, the lawyer's memo decisions, and the
// run's settings. It is the evidence for rules 2, 5 and 6 of CLAUDE.md.
import { useEffect, useState } from "react";

import { getRun } from "../api";
import { label, REASONS, TOOLS, USE_CASES } from "../labels";
import { href, useRoute } from "../router";
import { describeError, type UiError } from "../run";
import type { GateReport, RunView, ToolCall } from "../types";
import { dateTime, seconds } from "./format";

const USE_CASE_LABEL: Record<string, string> = Object.fromEntries(USE_CASES.map((item) => [item.value, item.label]));
const DECISIONS: Record<string, string> = { approved: "اعتُمد", edited: "عُدّل ثم اعتُمد", rejected: "رُفض" };

export function AuditPage() {
  const route = useRoute();
  const runId = route.params.get("run");
  const [run, setRun] = useState<RunView | null>(null);
  const [error, setError] = useState<UiError | null>(null);
  const [open, setOpen] = useState<number | null>(null);

  useEffect(() => {
    setRun(null);
    setError(null);
    if (runId) getRun(runId).then(setRun, (reason: unknown) => setError(describeError(reason)));
  }, [runId]);

  if (!runId) {
    return (
      <div className="page">
        <p className="empty">
          اختر مهمة من <a href={href("history")}>السجل</a> لعرض سجل تدقيقها.
        </p>
      </div>
    );
  }

  const trace = run?.trace ?? [];
  const slowest = Math.max(1, ...trace.map((call) => call.latency_ms ?? 0));
  const toolTotal = trace.reduce((sum, call) => sum + (call.latency_ms ?? 0), 0);
  const input = run?.input ?? {};
  const typed = String(input.question ?? input.facts ?? input.position ?? "");

  return (
    <div className="page audit">
      <div className="page-head">
        <div>
          <h2 className="page-title">سجل التدقيق</h2>
          <p className="page-lead">
            كل ما حُفظ عن هذه المهمة: استدعاءات الأدوات بمدخلاتها ونتائجها وزمنها، وتقرير بوابة الاستشهادات، وقرارات
            المحامي.
          </p>
        </div>
        {run && (
          <a className="button" href={href("workspace", { run: run.id })}>
            عرض الإجابة في مساحة العمل
          </a>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error.message}
        </p>
      )}
      {!run && !error && <p className="status">جارٍ التحميل…</p>}
      {run && (
        <>
          <section className="audit-summary">
            <div className="audit-input">
              <span className="tag">{label(USE_CASE_LABEL, run.use_case)}</span>{" "}
              {run.mode === "baseline" && <span className="tag">سير العمل الثابت</span>}
              <p>{typed || "—"}</p>
            </div>
            <dl className="kpis">
              <Kpi label="استدعاءات الأدوات" value={String(trace.length)} />
              <Kpi label="استدعاءات النموذج" value={String(run.meta.llm_calls ?? "—")} />
              <Kpi label="رموز الإدخال" value={(run.meta.tokens_in ?? 0).toLocaleString("en-US")} />
              <Kpi label="رموز الإخراج" value={(run.meta.tokens_out ?? 0).toLocaleString("en-US")} />
              <Kpi label="الزمن الكلي" value={seconds(run.meta.latency_ms)} />
              <Kpi label="زمن الأدوات" value={seconds(toolTotal)} />
            </dl>
            <dl className="settings">
              <div>
                <dt>المعرّف</dt>
                <dd>
                  <bdi className="code">{run.id}</bdi>
                </dd>
              </div>
              <div>
                <dt>النموذج</dt>
                <dd>
                  <bdi>
                    {run.meta.provider} / {run.meta.model}
                  </bdi>
                </dd>
              </div>
              <div>
                <dt>درجة الحرارة</dt>
                <dd>
                  <bdi>{run.meta.temperature ?? "—"}</bdi>
                </dd>
              </div>
              <div>
                <dt>إصدار التعليمات</dt>
                <dd>
                  <bdi>{run.meta.prompt_version ?? "—"}</bdi>
                </dd>
              </div>
              <div>
                <dt>الحالة</dt>
                <dd>{run.status}</dd>
              </div>
            </dl>
          </section>

          <section className="block">
            <h3 className="section-title">الخط الزمني للأدوات</h3>
            <p className="hint">
              طول الشريط يمثل زمن الأداة نسبةً إلى أبطأ استدعاء في المهمة. افتح أي خطوة لترى مدخلاتها ونتيجتها كما خُزنت
              وبصمتها (sha256).
            </p>
            {trace.length === 0 && <p className="empty">لم تستدعِ هذه المهمة أي أداة.</p>}
            <ol className="timeline">
              {trace.map((call) => (
                <Step
                  key={call.seq}
                  call={call}
                  width={((call.latency_ms ?? 0) / slowest) * 100}
                  open={open === call.seq}
                  onToggle={() => setOpen(open === call.seq ? null : call.seq)}
                />
              ))}
            </ol>
          </section>

          {run.gate_report && (
            <section className="block">
              <h3 className="section-title">بوابة الاستشهادات</h3>
              <div className="gate-compare">
                <GateCard title="المحاولة الأولى" report={run.gate_report.first_pass} />
                <span className="gate-arrow" aria-hidden="true">
                  ←
                </span>
                <GateCard title="بعد جولة الإصلاح (النهائي)" report={run.gate_report.final} />
              </div>
            </section>
          )}

          {run.approvals && run.approvals.length > 0 && (
            <section className="block">
              <h3 className="section-title">قرارات المحامي على أقسام المذكرة</h3>
              <ol className="decisions">
                {run.approvals.map((entry) => (
                  <li key={entry.section_key}>
                    <h4>
                      <bdi className="code">{entry.section_key}</bdi>{" "}
                      <span className={`pill ${entry.decision === "rejected" ? "bad" : "ok"}`}>{label(DECISIONS, entry.decision)}</span>
                    </h4>
                    <ul>
                      {entry.history.map((row, index) => (
                        <li key={index}>
                          <span className={`pill ${row.decision === "rejected" ? "bad" : "ok"}`}>
                            {label(DECISIONS, row.decision)}
                          </span>{" "}
                          <span className="hint">{dateTime(row.decided_at)}</span>
                          {row.note && <p className="decision-note">ملاحظة المحامي: {row.note}</p>}
                          {row.edited_text && <p className="decision-note">النص المعدّل: {row.edited_text}</p>}
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function Kpi({ label: name, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{value}</dd>
    </div>
  );
}

function Step({ call, width, open, onToggle }: { call: ToolCall; width: number; open: boolean; onToggle: () => void }) {
  return (
    <li className={call.error ? "has-error" : undefined}>
      <span className="step-num">{call.seq}</span>
      <div className="step-body">
        <button type="button" className="step-head" aria-expanded={open} onClick={onToggle}>
          <strong>{label(TOOLS, call.tool)}</strong>
          <code>{call.tool}</code>
          <span className="step-meta">
            <bdi>{call.result_count ?? 0}</bdi> نتيجة · {seconds(call.latency_ms)}
            {call.tokens_in ? (
              <>
                {" "}
                · <bdi>{call.tokens_in.toLocaleString("en-US")}</bdi> رمز
              </>
            ) : null}
          </span>
          {call.error && <span className="pill bad">{call.error}</span>}
        </button>
        <div className="step-bar">
          <div style={{ inlineSize: `${Math.max(width, 0.8)}%` }} />
        </div>
        {open && (
          <div className="step-detail">
            <h5>المدخلات</h5>
            <pre dir="ltr">{JSON.stringify(call.args, null, 2)}</pre>
            <h5>
              النتيجة كما خُزنت
              {call.result_size !== undefined && (
                <span className="hint">
                  {" "}
                  (<bdi>{call.result_size.toLocaleString("en-US")}</bdi> حرف)
                </span>
              )}
            </h5>
            <pre dir="auto">{JSON.stringify(call.result, null, 2)}</pre>
            {call.result_sha256 && (
              <p className="hint">
                sha256: <bdi className="code">{call.result_sha256}</bdi>
              </p>
            )}
          </div>
        )}
      </div>
    </li>
  );
}

function GateCard({ title, report }: { title: string; report: GateReport }) {
  return (
    <div className="gate-card">
      <h4>{title}</h4>
      <dl className="kpis small">
        <Kpi label="ادعاءات فُحصت" value={String(report.claims_checked)} />
        <Kpi label="اجتازت" value={String(report.claims_passed)} />
        <Kpi label="حُذفت" value={String(report.claims_dropped)} />
        <Kpi label="استشهادات صحيحة" value={`${report.citations_passed} / ${report.citations_checked}`} />
      </dl>
      {report.failures.length > 0 && (
        <ul className="failures">
          {report.failures.map((failure, index) => (
            <li key={index}>
              <s>{failure.text_ar}</s>
              <span className="hint"> — {failure.reasons.map((reason) => label(REASONS, reason)).join("، ")}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
