// The usage dashboard: live counts over every stored run (GET /api/stats). Which use cases
// ran, how they ended, which tools the agent chose, what the citation gate removed, how long
// runs took and how many tokens they used. Every chart here has one series, so it has no legend.
import { useEffect, useState } from "react";

import { getStats } from "../api";
import { ANSWER_LABELS, label, TOOLS, USE_CASES } from "../labels";
import { describeError, type UiError } from "../run";
import type { UsageStats } from "../types";
import { compact, percent, seconds } from "./format";

const USE_CASE_LABEL: Record<string, string> = Object.fromEntries(USE_CASES.map((item) => [item.value, item.label]));
const STATUS: Record<string, string> = {
  completed: "مكتملة",
  running: "قيد التنفيذ",
  paused: "بانتظار المحامي",
  awaiting_approval: "بانتظار الاعتماد",
  failed: "فشلت",
};
const ENDINGS: Record<string, string> = { ...ANSWER_LABELS, answer: "إجابة كاملة", not_found: "لم يُعثر في المصادر" };

export function DashboardPage() {
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [error, setError] = useState<UiError | null>(null);
  const [hover, setHover] = useState<string | null>(null);

  function load() {
    getStats().then(setStats, (reason: unknown) => setError(describeError(reason)));
  }

  useEffect(load, []);

  if (error)
    return (
      <div className="page">
        <p className="error" role="alert">
          {error.message}
        </p>
      </div>
    );
  if (!stats)
    return (
      <div className="page">
        <p className="status">جارٍ التحميل…</p>
      </div>
    );

  const toolCalls = stats.tools.reduce((sum, tool) => sum + tool.calls, 0);
  const completed = stats.by_status.completed ?? 0;
  const gate = stats.gate;
  const maxDay = Math.max(1, ...stats.per_day.map(([, count]) => count));
  const maxTool = Math.max(1, ...stats.tools.map((tool) => tool.calls));

  return (
    <div className="page dashboard">
      <div className="page-head">
        <div>
          <h2 className="page-title">لوحة الإحصاءات</h2>
          <p className="page-lead">أرقام حية من كل المهام المحفوظة في قاعدة البيانات وسجل التدقيق.</p>
        </div>
        <button type="button" onClick={load}>
          تحديث
        </button>
      </div>

      <section className="stats six">
        <Tile value={stats.runs.toLocaleString("en-US")} label="مهمة محفوظة" />
        <Tile value={percent(stats.runs ? completed / stats.runs : null, 0)} label="اكتملت" />
        <Tile value={stats.runs ? (toolCalls / stats.runs).toFixed(1) : "—"} label="أداة لكل مهمة في المتوسط" />
        <Tile
          value={percent(gate.claims_checked ? gate.claims_passed / gate.claims_checked : null)}
          label="من الادعاءات اجتاز البوابة"
        />
        <Tile value={gate.claims_dropped.toLocaleString("en-US")} label="ادعاءً حذفته البوابة" />
        <Tile value={compact(stats.tokens.in)} label="رمز إدخال مستهلك" />
      </section>

      <section className="block">
        <h3 className="section-title">المهام يوماً بيوم</h3>
        <div className="columns" role="img" aria-label="عدد المهام في كل يوم">
          {stats.per_day.map(([day, count]) => (
            <div
              key={day}
              className={`column ${hover && hover !== day ? "dim" : ""}`}
              onMouseEnter={() => setHover(day)}
              onMouseLeave={() => setHover(null)}
            >
              <span className="column-value">{hover === day || stats.per_day.length <= 14 ? count : ""}</span>
              <div className="column-bar" style={{ blockSize: `${(count / maxDay) * 100}%` }} />
              <span className="column-label">
                <bdi>{day.slice(5)}</bdi>
              </span>
              {hover === day && (
                <div className="tooltip" role="tooltip">
                  <bdi>{day}</bdi>: <bdi>{count}</bdi> مهمة
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="block two-col">
        <div>
          <h3 className="section-title">الأدوات التي اختارها الوكيل</h3>
          <div className="hbars">
            {stats.tools.map((tool) => (
              <div className="hbar" key={tool.tool}>
                <span className="hbar-label">
                  {TOOLS[tool.tool] ?? "أداة غير مسموحة (رفضها الحزام)"}
                  <code>{tool.tool}</code>
                </span>
                <div className="track">
                  <div className="bar agent" style={{ inlineSize: `${(tool.calls / maxTool) * 100}%` }} />
                </div>
                <span className="hbar-value">
                  <bdi>{tool.calls}</bdi>
                  <small>
                    {seconds(tool.avg_latency_ms)}
                    {tool.errors > 0 && <> · {tool.errors} خطأ</>}
                  </small>
                </span>
              </div>
            ))}
          </div>
          <p className="hint">
            الرقم عدد الاستدعاءات، وتحته متوسط زمن الأداة وعدد الاستدعاءات التي أعادت خطأ (مثل «لا نتائج»). الأداة غير
            المسموحة جاءت من مهمة اختبار بنموذج مُبرمج: طُلبت أداة خارج القائمة فرفضها الحزام وسجّلها.
          </p>
        </div>
        <div>
          <h3 className="section-title">بوابة الاستشهادات</h3>
          <div className="funnel">
            <FunnelRow label="ادعاءات فُحصت" value={gate.claims_checked} max={gate.claims_checked} />
            <FunnelRow label="اجتازت" value={gate.claims_passed} max={gate.claims_checked} />
            <FunnelRow label="حُذفت في المحاولة الأولى" value={gate.first_pass_dropped} max={gate.claims_checked} tone="bad" />
            <FunnelRow label="حُذفت نهائياً بعد الإصلاح" value={gate.claims_dropped} max={gate.claims_checked} tone="bad" />
          </div>
          <p className="hint">
            استشهادات صحيحة: <bdi>{gate.citations_passed.toLocaleString("en-US")}</bdi> من{" "}
            <bdi>{gate.citations_checked.toLocaleString("en-US")}</bdi>. لا يُعرض على المحامي إلا ما اجتاز.
          </p>
        </div>
      </section>

      <section className="block three-col">
        <Breakdown title="حسب نوع المهمة" counts={stats.by_use_case} names={USE_CASE_LABEL} />
        <Breakdown title="كيف انتهت المهام البحثية" counts={stats.by_label} names={ENDINGS} />
        <Breakdown title="حسب الحالة" counts={stats.by_status} names={STATUS} />
      </section>

      <section className="block two-col">
        <div>
          <h3 className="section-title">الزمن الوسيط للمهام المكتملة</h3>
          <table>
            <thead>
              <tr>
                <th>نوع المهمة</th>
                <th>الزمن الوسيط</th>
                <th>عدد المهام</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(stats.latency).map(([useCase, row]) => (
                <tr key={useCase}>
                  <td>{label(USE_CASE_LABEL, useCase)}</td>
                  <td>{seconds(row.median_ms)}</td>
                  <td>{row.runs}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">مهمة المذكرة تُحسب قسماً بقسم، فيظهر زمنها لكل قرار.</p>
        </div>
        <div>
          <h3 className="section-title">النموذج والرموز</h3>
          <table>
            <tbody>
              <tr>
                <td>استدعاءات النموذج</td>
                <td>{stats.tokens.llm_calls.toLocaleString("en-US")}</td>
              </tr>
              <tr>
                <td>رموز الإدخال</td>
                <td>{stats.tokens.in.toLocaleString("en-US")}</td>
              </tr>
              <tr>
                <td>رموز الإخراج</td>
                <td>{stats.tokens.out.toLocaleString("en-US")}</td>
              </tr>
              <tr>
                <td>الوكيل / سير العمل الثابت</td>
                <td>
                  <bdi>{stats.by_mode.agent ?? 0}</bdi> / <bdi>{stats.by_mode.baseline ?? 0}</bdi>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function Tile({ value, label: name }: { value: string; label: string }) {
  return (
    <div className="stat">
      <strong>
        <bdi dir="ltr">{value}</bdi>
      </strong>
      <span>{name}</span>
    </div>
  );
}

function FunnelRow({ label: name, value, max, tone }: { label: string; value: number; max: number; tone?: string }) {
  return (
    <div className="hbar">
      <span className="hbar-label">{name}</span>
      <div className="track">
        <div className={`bar ${tone === "bad" ? "danger" : "agent"}`} style={{ inlineSize: `${max ? (value / max) * 100 : 0}%` }} />
      </div>
      <span className="hbar-value">
        <bdi>{value.toLocaleString("en-US")}</bdi>
      </span>
    </div>
  );
}

function Breakdown({ title, counts, names }: { title: string; counts: Record<string, number>; names: Record<string, string> }) {
  const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...rows.map(([, count]) => count));
  return (
    <div className="breakdown">
      <h3 className="section-title">{title}</h3>
      <div className="hbars">
        {rows.map(([key, count]) => (
          <div className="hbar" key={key}>
            <span className="hbar-label">{label(names, key)}</span>
            <div className="track">
              <div className="bar agent" style={{ inlineSize: `${(count / max) * 100}%` }} />
            </div>
            <span className="hbar-value">
              <bdi>{count}</bdi>
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
