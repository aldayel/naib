// Evaluation results: the agent against the fixed workflow on the golden set. Every figure
// is read from ui/src/data/eval-summary.json, which scripts/export_eval_summary.py copies
// from evals/results/<run>/metrics.json (the same file behind docs/eval-report.md).
import { useMemo, useState } from "react";

import evalData from "../data/eval-summary.json";
import { USE_CASES } from "../labels";
import { number, percent, seconds } from "./format";

type Interval = { mean: number; ci95: number[]; items: number };
type Side = "agent" | "baseline";

const SIDES: { side: Side; label: string }[] = [
  { side: "agent", label: "الوكيل" },
  { side: "baseline", label: "سير العمل الثابت" },
];

const { manifest, summary, paired, rubric, runs } = evalData;

const QUALITY: { key: string; label: string; better: "higher" | "lower"; get: (side: Side) => Interval }[] = [
  { key: "correct", label: "سلوك صحيح (المؤشر الآلي)", better: "higher", get: (s) => summary[s].correct_behaviour },
  { key: "source", label: "استشهد بالمصدر المتوقع", better: "higher", get: (s) => summary[s].expected_source_cited },
  { key: "hit", label: "المصدر المتوقع ضمن أول 10 نتائج", better: "higher", get: (s) => summary[s].retrieval.hit_at_10 },
  { key: "abstain", label: "امتناع صحيح (أسئلة خارج المصادر)", better: "higher", get: (s) => summary[s].abstention_correct },
  { key: "deadline", label: "أعطى الموعد المتوقع", better: "higher", get: (s) => summary[s].expected_deadline_given },
  { key: "judgment", label: "استشهد بالحكم المشابه المتوقع", better: "higher", get: (s) => summary[s].expected_judgment_cited },
  { key: "wrong", label: "امتنع خطأً عن سؤال له جواب", better: "lower", get: (s) => summary[s].wrongly_abstained },
];

const COST: { label: string; get: (side: Side) => number; show: (v: number) => string }[] = [
  { label: "استدعاءات الأدوات لكل مهمة", get: (s) => summary[s].cost.tool_calls_mean, show: (v) => number(v) },
  { label: "استدعاءات النموذج لكل مهمة", get: (s) => summary[s].cost.llm_calls_mean, show: (v) => number(v) },
  {
    label: "رموز الإدخال لكل مهمة",
    get: (s) => summary[s].cost.tokens_in_mean,
    show: (v) => Math.round(v).toLocaleString("en-US"),
  },
  { label: "الزمن الوسيط (p50)", get: (s) => summary[s].cost.latency_ms_p50, show: seconds },
  { label: "زمن p95", get: (s) => summary[s].cost.latency_ms_p95, show: seconds },
];

const USE_CASE_LABEL: Record<string, string> = Object.fromEntries(USE_CASES.map((item) => [item.value, item.label]));
const DIFFICULTY: Record<string, string> = {
  easy: "مباشر",
  contested: "خلافي",
  paraphrase: "صياغة مختلفة",
  not_in_corpus: "خارج المصادر",
};

type Row = { id: string; useCase: string; difficulty: string; agent?: (typeof runs)[number]; baseline?: (typeof runs)[number] };

function itemRows(): Row[] {
  const rows = new Map<string, Row>();
  for (const run of runs) {
    const row = rows.get(run.item_id) ?? { id: run.item_id, useCase: run.use_case, difficulty: run.difficulty };
    row[run.mode as Side] = run;
    rows.set(run.item_id, row);
  }
  return [...rows.values()].sort((a, b) => a.id.localeCompare(b.id));
}

export function EvalPage() {
  const [hover, setHover] = useState<string | null>(null);
  const [filter, setFilter] = useState<"all" | "agent" | "baseline">("all");
  const rows = useMemo(itemRows, []);
  const agentBetter = new Set(paired.correct_behaviour.agent_better);
  const baselineBetter = new Set(paired.correct_behaviour.baseline_better);
  const shownRows = rows.filter(
    (row) => filter === "all" || (filter === "agent" ? agentBetter.has(row.id) : baselineBetter.has(row.id)),
  );
  const diff = paired.correct_behaviour;
  const includesZero = diff.ci95[0] <= 0 && diff.ci95[1] >= 0;

  return (
    <div className="page eval">
      <div className="page-head">
        <div>
          <h2 className="page-title">نتائج التقييم: الوكيل مقابل سير العمل الثابت</h2>
          <p className="page-lead">
            سؤال المشروع البحثي: هل يتفوق الوكيل الذي يختار أدواته على سير عمل ثابت (بحث ثم إجابة) بالفهرس نفسه
            والنموذج نفسه، وبأي كلفة؟
          </p>
        </div>
      </div>

      <dl className="manifest">
        <div>
          <dt>النموذج</dt>
          <dd>
            <bdi>{manifest.model}</bdi>
          </dd>
        </div>
        <div>
          <dt>المجموعة الذهبية</dt>
          <dd>
            <bdi>{manifest.item_count}</bdi> سؤالاً × <bdi>{manifest.repetitions}</bdi> تكرار
          </dd>
        </div>
        <div>
          <dt>الاسترجاع</dt>
          <dd>
            <bdi>{manifest.retrieval_mode}</bdi>
          </dd>
        </div>
        <div>
          <dt>الحدود</dt>
          <dd>
            <bdi>{manifest.budget.tool_calls}</bdi> أداة · <bdi>{manifest.budget.tokens.toLocaleString("en-US")}</bdi> رمز
          </dd>
        </div>
        <div>
          <dt>التاريخ</dt>
          <dd>
            <bdi>{manifest.created.slice(0, 10)}</bdi>
          </dd>
        </div>
      </dl>

      <section className="verdict">
        <h3>الخلاصة</h3>
        <p>
          الفرق في السلوك الصحيح (الوكيل ناقص سير العمل الثابت) هو{" "}
          <strong>
            <bdi dir="ltr">
              {diff.mean_difference >= 0 ? "+" : ""}
              {percent(diff.mean_difference)}
            </bdi>
          </strong>{" "}
          بفاصل ثقة 95% من <bdi dir="ltr">{percent(diff.ci95[0])}</bdi> إلى <bdi dir="ltr">{percent(diff.ci95[1])}</bdi>.{" "}
          {includesZero
            ? "الفاصل يشمل الصفر، فهذه الجولة لا تثبت فرقاً موثوقاً في الصحة بين الطريقتين."
            : "الفاصل لا يشمل الصفر."}{" "}
          في المقابل استخدم الوكيل في المتوسط <bdi>{number(paired.tool_calls.mean_difference)}</bdi> استدعاء أداة
          إضافياً و<bdi>{seconds(paired.latency_ms.mean_difference)}</bdi> إضافية لكل مهمة.
        </p>
        <p className="hint">
          المؤشر الآلي يُحسب بالكود من المجموعة الذهبية وليس هو نجاح المهمة؛ نجاح المهمة يقيمه شخصان وفق معيار
          التقييم البشري{rubric.graded_by_both === 0 ? "، ولم يكتمل بعد." : "."}
        </p>
      </section>

      <section className="block">
        <div className="chart-head">
          <h3 className="section-title">الجودة</h3>
          <Legend />
        </div>
        <p className="hint">المتوسط لكل طريقة، والخط الرفيع فاصل ثقة 95% (bootstrap). n عدد الأسئلة المعنية.</p>
        <div className="bars" role="table" aria-label="مقاييس الجودة">
          {QUALITY.map((metric) => (
            <div className="bar-group" role="row" key={metric.key}>
              <div className="bar-label" role="rowheader">
                {metric.label}
                {metric.better === "lower" && <span className="hint"> (الأقل أفضل)</span>}
                <span className="n" dir="ltr">
                  n={metric.get("agent").items}
                </span>
              </div>
              {SIDES.map(({ side, label }) => {
                const value = metric.get(side);
                const id = `${metric.key}-${side}`;
                return (
                  <div
                    className={`bar-row ${hover && hover !== id ? "dim" : ""}`}
                    role="cell"
                    key={side}
                    onMouseEnter={() => setHover(id)}
                    onMouseLeave={() => setHover(null)}
                    tabIndex={0}
                    onFocus={() => setHover(id)}
                    onBlur={() => setHover(null)}
                    aria-label={`${label}: ${percent(value.mean)}، فاصل الثقة ${percent(value.ci95[0])} إلى ${percent(value.ci95[1])}`}
                  >
                    <div className="track">
                      <div className={`bar ${side}`} style={{ inlineSize: `${Math.max(value.mean * 100, 0.6)}%` }} />
                      <div
                        className="ci"
                        style={{
                          insetInlineStart: `${value.ci95[0] * 100}%`,
                          inlineSize: `${(value.ci95[1] - value.ci95[0]) * 100}%`,
                        }}
                      />
                    </div>
                    <span className="bar-value">{percent(value.mean)}</span>
                    {hover === id && (
                      <div className="tooltip" role="tooltip">
                        <strong>{label}</strong> · {metric.label}
                        <br />
                        <bdi dir="ltr">
                          {percent(value.mean)} [{percent(value.ci95[0])}, {percent(value.ci95[1])}] · n={value.items}
                        </bdi>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </section>

      <section className="block">
        <div className="chart-head">
          <h3 className="section-title">الكلفة</h3>
          <Legend />
        </div>
        <p className="hint">لكل مقياس مقياسه الخاص، فلا تُقارن الأطوال بين البطاقات.</p>
        <div className="cost-grid">
          {COST.map((metric) => {
            const max = Math.max(metric.get("agent"), metric.get("baseline"));
            return (
              <div className="cost-card" key={metric.label}>
                <h4>{metric.label}</h4>
                {SIDES.map(({ side, label }) => (
                  <div className="cost-row" key={side}>
                    <span className="cost-side">{label}</span>
                    <div className="track">
                      <div className={`bar ${side}`} style={{ inlineSize: `${(metric.get(side) / max) * 100}%` }} />
                    </div>
                    <span className="bar-value">{metric.show(metric.get(side))}</span>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
        <p className="hint">الزمن يشمل الانتظار الذي يضيفه محول النموذج بين الطلبات احتراماً لحدود المعدل.</p>
      </section>

      <section className="block two-col">
        <div>
          <h3 className="section-title">أمانة الاستشهادات</h3>
          <table>
            <thead>
              <tr>
                <th>المقياس</th>
                <th>الوكيل</th>
                <th>سير العمل الثابت</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>دقة الاستشهاد قبل البوابة (تقيس النموذج)</td>
                <td>{percent(summary.agent.citation_precision_before_gate)}</td>
                <td>{percent(summary.baseline.citation_precision_before_gate)}</td>
              </tr>
              <tr>
                <td>ادعاءات غير مسندة قبل البوابة</td>
                <td>{percent(summary.agent.unsupported_claim_rate_before_gate)}</td>
                <td>{percent(summary.baseline.unsupported_claim_rate_before_gate)}</td>
              </tr>
              <tr>
                <td>ادعاءات حُذفت بعد جولة الإصلاح</td>
                <td>{summary.agent.claims_dropped_after_repair}</td>
                <td>{summary.baseline.claims_dropped_after_repair}</td>
              </tr>
              <tr>
                <td>استشهادات عُرضت على المحامي</td>
                <td>{summary.agent.citations_shown}</td>
                <td>{summary.baseline.citations_shown}</td>
              </tr>
              <tr>
                <td>دقة الاستشهاد بعد البوابة</td>
                <td colSpan={2}>100% بالبناء: لا يمر إلا ما طابق المصدر حرفياً</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div>
          <h3 className="section-title">الموثوقية</h3>
          <table>
            <thead>
              <tr>
                <th>المقياس</th>
                <th>الوكيل</th>
                <th>سير العمل الثابت</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>مهام أنهتها الحدود</td>
                <td>{summary.agent.budget_exhausted_runs}</td>
                <td>{summary.baseline.budget_exhausted_runs}</td>
              </tr>
              <tr>
                <td>مهام فشلت</td>
                <td>{summary.agent.failed_runs}</td>
                <td>{summary.baseline.failed_runs}</td>
              </tr>
              <tr>
                <td>نسبة طلب توضيح من المحامي</td>
                <td>{percent(summary.agent.clarification_rate)}</td>
                <td>{percent(summary.baseline.clarification_rate)}</td>
              </tr>
              <tr>
                <td>MRR</td>
                <td>{number(summary.agent.retrieval.mrr.mean, 3)}</td>
                <td>{number(summary.baseline.retrieval.mrr.mean, 3)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="block">
        <div className="chart-head">
          <h3 className="section-title">النتائج سؤالاً سؤالاً</h3>
          <div className="filters" role="group" aria-label="تصفية الأسئلة">
            <button type="button" aria-pressed={filter === "all"} onClick={() => setFilter("all")}>
              الكل (<bdi>{rows.length}</bdi>)
            </button>
            <button type="button" aria-pressed={filter === "agent"} onClick={() => setFilter("agent")}>
              تفوق الوكيل (<bdi>{agentBetter.size}</bdi>)
            </button>
            <button type="button" aria-pressed={filter === "baseline"} onClick={() => setFilter("baseline")}>
              تفوق سير العمل (<bdi>{baselineBetter.size}</bdi>)
            </button>
          </div>
        </div>
        <div className="table-scroll">
          <table className="items">
            <thead>
              <tr>
                <th>السؤال</th>
                <th>المهمة</th>
                <th>النوع</th>
                <th>الوكيل</th>
                <th>أدوات الوكيل</th>
                <th>سير العمل</th>
                <th>زمن الوكيل</th>
              </tr>
            </thead>
            <tbody>
              {shownRows.map((row) => (
                <tr key={row.id}>
                  <td>
                    <bdi className="code">{row.id}</bdi>
                  </td>
                  <td>{USE_CASE_LABEL[row.useCase] ?? row.useCase}</td>
                  <td>{DIFFICULTY[row.difficulty] ?? row.difficulty}</td>
                  <td>
                    <Pass value={row.agent?.correct_behaviour} />
                  </td>
                  <td>
                    <bdi>{row.agent?.tool_calls ?? "—"}</bdi>
                  </td>
                  <td>
                    <Pass value={row.baseline?.correct_behaviour} />
                  </td>
                  <td>{seconds(row.agent?.latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="hint">
          المصدر: <bdi className="code">{manifest.run_dir}/metrics.json</bdi> والتقرير الكامل في{" "}
          <bdi className="code">docs/eval-report.md</bdi>.
        </p>
      </section>
    </div>
  );
}

function Legend() {
  return (
    <ul className="legend" aria-label="مفتاح الألوان">
      {SIDES.map(({ side, label }) => (
        <li key={side}>
          <span className={`swatch ${side}`} aria-hidden="true" />
          {label}
        </li>
      ))}
    </ul>
  );
}

function Pass({ value }: { value: boolean | null | undefined }) {
  if (value === null || value === undefined) return <span className="hint">—</span>;
  return value ? <span className="pill ok">✓ صحيح</span> : <span className="pill bad">✗ خطأ</span>;
}
