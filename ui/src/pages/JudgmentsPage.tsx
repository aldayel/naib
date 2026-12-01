// The judgment browser: search the indexed commercial-court judgments by word, year, outcome
// and court (GET /api/judgments), and read one judgment section by section
// (GET /api/judgments/{id}). The text is the pseudonymized text the agent searches and cites.
import { useEffect, useState, type FormEvent } from "react";

import { getJudgment, getJudgmentFacets, searchJudgments } from "../api";
import { JUDGMENT_SECTIONS, label, OUTCOMES } from "../labels";
import { go, useRoute } from "../router";
import { describeError, type UiError } from "../run";
import type { JudgmentDetail, JudgmentFacets, JudgmentPage } from "../types";

const PAGE_SIZE = 20;
const OUTCOME_TONE: Record<string, string> = {
  accepted: "ok",
  rejected: "bad",
  partial: "warn",
  dismissed_jurisdiction: "info",
};

export function JudgmentsPage() {
  const route = useRoute();
  const openId = Number(route.params.get("id")) || null;
  const [facets, setFacets] = useState<JudgmentFacets | null>(null);
  const [draft, setDraft] = useState("");
  const [filters, setFilters] = useState({ q: "", year: "", outcome: "", court: "" });
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<JudgmentPage | null>(null);
  const [detail, setDetail] = useState<JudgmentDetail | null>(null);
  const [error, setError] = useState<UiError | null>(null);

  useEffect(() => {
    getJudgmentFacets().then(setFacets, (reason: unknown) => setError(describeError(reason)));
  }, []);

  useEffect(() => {
    setPage(null);
    searchJudgments(filters, offset).then(setPage, (reason: unknown) => setError(describeError(reason)));
  }, [filters, offset]);

  useEffect(() => {
    setDetail(null);
    if (openId) getJudgment(openId).then(setDetail, (reason: unknown) => setError(describeError(reason)));
  }, [openId]);

  function setFilter(key: keyof typeof filters, value: string) {
    setOffset(0);
    setFilters((old) => ({ ...old, [key]: value }));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setFilter("q", draft.trim());
  }

  const total = page?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const current = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2 className="page-title">أحكام المحاكم التجارية</h2>
          <p className="page-lead">
            الأحكام المفهرسة التي يبحث فيها الوكيل، بنصها بعد استبدال أسماء الأطراف برموز. ابحث بكلمة أو صفِّ بالسنة
            والنتيجة والمحكمة.
          </p>
        </div>
      </div>
      {error && (
        <p className="error" role="alert">
          {error.message}
        </p>
      )}

      <form className="judgment-search" onSubmit={submit} role="search">
        <input
          type="search"
          placeholder="مثال: شرط التحكيم، عقد توريد، شيك…"
          aria-label="ابحث في الأحكام"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
        />
        <button type="submit" className="primary">
          بحث
        </button>
        <select aria-label="السنة" value={filters.year} onChange={(event) => setFilter("year", event.target.value)}>
          <option value="">كل السنوات</option>
          {facets?.years.map((facet) => (
            <option key={facet.value} value={facet.value}>
              {facet.value}هـ ({facet.count})
            </option>
          ))}
        </select>
        <select
          aria-label="النتيجة"
          value={filters.outcome}
          onChange={(event) => setFilter("outcome", event.target.value)}
        >
          <option value="">كل النتائج</option>
          {facets?.outcomes.map((facet) => (
            <option key={facet.value} value={facet.value}>
              {label(OUTCOMES, facet.value)} ({facet.count})
            </option>
          ))}
        </select>
        <select aria-label="المحكمة" value={filters.court} onChange={(event) => setFilter("court", event.target.value)}>
          <option value="">كل المحاكم</option>
          {facets?.courts.map((facet) => (
            <option key={facet.value} value={facet.value}>
              {facet.value} ({facet.count})
            </option>
          ))}
        </select>
      </form>

      {facets && (
        <div className="outcome-strip" aria-label="توزيع النتائج">
          {facets.outcomes.map((facet) => {
            const all = facets.outcomes.reduce((sum, item) => sum + item.count, 0);
            return (
              <button
                key={facet.value}
                type="button"
                className={`outcome-seg ${OUTCOME_TONE[facet.value] ?? "neutral"}`}
                style={{ flexGrow: facet.count }}
                aria-pressed={filters.outcome === facet.value}
                title={`${label(OUTCOMES, facet.value)}: ${facet.count} (${Math.round((facet.count / all) * 100)}%)`}
                onClick={() => setFilter("outcome", filters.outcome === facet.value ? "" : facet.value)}
              >
                <span>{label(OUTCOMES, facet.value)}</span>
                <bdi>{facet.count}</bdi>
              </button>
            );
          })}
        </div>
      )}

      <div className="judgments">
        <section className="judgment-results" aria-live="polite">
          <p className="hint">
            {page ? (
              <>
                <bdi>{total.toLocaleString("en-US")}</bdi> حكماً
                {filters.q && (
                  <>
                    {" "}
                    تحتوي «{filters.q}»
                  </>
                )}
              </>
            ) : (
              "جارٍ البحث…"
            )}
          </p>
          {page && page.items.length === 0 && <p className="empty">لا توجد أحكام مطابقة.</p>}
          <ul>
            {page?.items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  aria-current={item.id === openId ? "true" : undefined}
                  onClick={() => go("judgments", { id: String(item.id) })}
                >
                  <span className="judgment-head">
                    <strong>
                      القضية <bdi>{item.case_number}</bdi>
                    </strong>
                    <span className={`pill ${OUTCOME_TONE[item.outcome] ?? "info"}`}>{label(OUTCOMES, item.outcome)}</span>
                  </span>
                  <span className="hint">
                    {item.court ?? "—"} · <bdi>{item.year_ah}</bdi>هـ
                  </span>
                  <span className="judgment-snippet">{item.snippet}</span>
                </button>
              </li>
            ))}
          </ul>
          {total > PAGE_SIZE && (
            <nav className="pager" aria-label="الصفحات">
              <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>
                السابق
              </button>
              <span>
                <bdi>{current}</bdi> من <bdi>{pages}</bdi>
              </span>
              <button type="button" disabled={current >= pages} onClick={() => setOffset(offset + PAGE_SIZE)}>
                التالي
              </button>
            </nav>
          )}
        </section>

        <section className="judgment-reader">
          {!openId && <p className="empty-reader">اختر حكماً من القائمة لقراءته.</p>}
          {openId && !detail && !error && <p className="status">جارٍ تحميل الحكم…</p>}
          {detail && (
            <>
              <header className="reader-head">
                <div>
                  <h3>
                    القضية رقم <bdi>{detail.case_number}</bdi> لعام <bdi>{detail.year_ah}</bdi>هـ
                  </h3>
                  <p className="hint">
                    {[detail.court, detail.circuit, detail.city].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <span className={`pill ${OUTCOME_TONE[detail.outcome] ?? "info"}`}>{label(OUTCOMES, detail.outcome)}</span>
              </header>
              {detail.citations.length > 0 && (
                <div className="cited-laws">
                  <span className="hint">مواد استشهد بها الحكم:</span>
                  {detail.citations.map(([law, article]) => (
                    <a key={`${law}-${article}`} className="chip" href={`#/library?law=${encodeURIComponent(law)}`}>
                      {law}
                      {article !== null && <> — المادة {article}</>}
                    </a>
                  ))}
                </div>
              )}
              {detail.sections.map((section) => (
                <article key={section.section} className={`judgment-section section-${section.section}`}>
                  <h4>{label(JUDGMENT_SECTIONS, section.section)}</h4>
                  <p>{section.text}</p>
                </article>
              ))}
              <p className="hint">
                أسماء الأطراف مستبدلة برموز مثل «شركة [أ]» عند الإدخال. الاستبدال آلي بالقواعد وقد يفوته بعض الأسماء.
              </p>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
