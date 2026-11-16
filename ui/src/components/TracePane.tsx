// Pane 2: the audit trail. One card per tool call as it happens, then the citation-gate
// report. Claims the gate removed are shown ONLY here, struck through, with the reasons.
import { answerOf } from "../run";
import { label, REASONS, TOOLS } from "../labels";
import type { GateReport, RunView, ToolCall } from "../types";

interface Props {
  trace: ToolCall[];
  gate: GateReport | null;
  run: RunView | null;
  busy: boolean;
  budget: number | null;
}

const STATUS_TEXT: Record<string, string> = {
  running: "جارٍ التنفيذ…",
  paused: "متوقفة بانتظار إجابة المحامي",
  awaiting_approval: "بانتظار قرار المحامي على القسم المقترح",
  completed: "اكتملت المهمة",
  failed: "فشلت المهمة",
};

/** A tool argument as text: strings as they are, everything else as JSON. */
function show(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

function ToolCard({ call }: { call: ToolCall }) {
  return (
    <li className="card tool" data-testid="tool-card">
      <h3>
        <span className="seq">
          <bdi>{call.seq}</bdi>
        </span>
        {label(TOOLS, call.tool)} <bdi className="code">{call.tool}</bdi>
      </h3>
      <dl className="args">
        {Object.entries(call.args).map(([name, value]) => (
          <div key={name}>
            <dt>
              <bdi className="code">{name}</bdi>
            </dt>
            <dd dir="auto">{show(value)}</dd>
          </div>
        ))}
      </dl>
      <p className="hint">
        عدد النتائج: <bdi>{call.result_count ?? 0}</bdi> · الزمن: <bdi>{call.latency_ms ?? 0}</bdi> م.ث
      </p>
      {call.error && (
        <p className="tool-error">
          خطأ: <bdi>{call.error}</bdi>
        </p>
      )}
    </li>
  );
}

function GateCard({ gate }: { gate: GateReport }) {
  return (
    <div className="card gate" data-testid="gate-report">
      <h3>تقرير بوابة الاستشهادات</h3>
      <dl className="counts">
        <div>
          <dt>ادعاءات فُحصت</dt>
          <dd>
            <bdi>{gate.claims_checked}</bdi>
          </dd>
        </div>
        <div>
          <dt>اجتازت</dt>
          <dd className="ok">
            <bdi>{gate.claims_passed}</bdi>
          </dd>
        </div>
        <div>
          <dt>حُذفت</dt>
          <dd className={gate.claims_dropped > 0 ? "bad" : ""}>
            <bdi>{gate.claims_dropped}</bdi>
          </dd>
        </div>
      </dl>
      <p className="hint">
        الاستشهادات: فُحص <bdi>{gate.citations_checked}</bdi> واجتاز <bdi>{gate.citations_passed}</bdi>
      </p>
    </div>
  );
}

export function TracePane({ trace, gate, run, busy, budget }: Props) {
  const status = busy ? "running" : run?.status;
  const unsupported = busy ? [] : (answerOf(run)?.unsupported ?? []);
  // Deadlines the gate removed are not claims, so they only appear among the gate failures.
  const droppedDeadlines = (gate?.failures ?? []).filter((failure) => failure.claim === null);
  const removed = [...unsupported, ...droppedDeadlines];

  return (
    <section className="pane" aria-labelledby="trace-title">
      <h2 id="trace-title">سجل التنفيذ</h2>
      <p role="status" className="status">
        {status ? STATUS_TEXT[status] : "لم تبدأ مهمة بعد."}
      </p>
      <ol className="cards" aria-label="استدعاءات الأدوات">
        {trace.map((call) => (
          <ToolCard key={call.seq} call={call} />
        ))}
      </ol>
      {trace.length > 0 && (
        <p className="hint">
          استدعاءات الأدوات: <bdi>{trace.length}</bdi>
          {/* The budget is per drafted section, so a memo's running total is shown without it. */}
          {budget !== null && run?.use_case !== "UC-3" && (
            <>
              {" "}
              من ميزانية <bdi>{budget}</bdi>
            </>
          )}
          {!busy && run?.meta.latency_ms != null && (
            <>
              {" "}
              · الزمن الكلي: <bdi>{run.meta.latency_ms}</bdi> م.ث
            </>
          )}
        </p>
      )}
      {gate && <GateCard gate={gate} />}
      {removed.length > 0 && (
        <div className="card removed" data-testid="unsupported">
          <h3>ادعاءات حُذفت لعدم ثبوت سندها</h3>
          <ul>
            {removed.map((claim, index) => (
              <li key={index}>
                <s>{claim.text_ar}</s>
                <span className="reasons">{claim.reasons.map((reason) => label(REASONS, reason)).join("، ")}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
