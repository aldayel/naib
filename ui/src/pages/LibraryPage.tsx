// The law library: every law the tools can search (GET /api/laws) and, for the chosen law,
// its articles in order (GET /api/laws/articles). The text is exactly what the agent cites.
import { useEffect, useMemo, useState } from "react";

import { getLaw, listLaws } from "../api";
import { go, useRoute } from "../router";
import { describeError, type UiError } from "../run";
import type { LawSummary, LawText } from "../types";

const TIERS: Record<string, string> = { core: "أساسي", procedure: "إجرائي", supporting: "مساند" };

function normalize(text: string): string {
  // Enough folding for a search box; the backend uses naib.text.normalize for real search.
  return text
    .replace(/[ً-ْٰـ]/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه");
}

export function LibraryPage() {
  const route = useRoute();
  const selected = route.params.get("law");
  const [laws, setLaws] = useState<LawSummary[] | null>(null);
  const [law, setLaw] = useState<LawText | null>(null);
  const [lawQuery, setLawQuery] = useState("");
  const [articleQuery, setArticleQuery] = useState("");
  const [error, setError] = useState<UiError | null>(null);

  useEffect(() => {
    listLaws().then(setLaws, (reason: unknown) => setError(describeError(reason)));
  }, []);

  useEffect(() => {
    setLaw(null);
    setArticleQuery("");
    if (selected) getLaw(selected).then(setLaw, (reason: unknown) => setError(describeError(reason)));
  }, [selected]);

  const shownLaws = useMemo(() => {
    const q = normalize(lawQuery.trim());
    return (laws ?? []).filter((item) => !q || normalize(item.name).includes(q));
  }, [laws, lawQuery]);

  const shownArticles = useMemo(() => {
    const q = normalize(articleQuery.trim());
    return (law?.articles ?? []).filter((item) => !q || normalize(item.text).includes(q) || String(item.number) === q);
  }, [law, articleQuery]);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2 className="page-title">مكتبة الأنظمة</h2>
          <p className="page-lead">
            الأنظمة التي يبحث فيها الوكيل، بنصوصها كما خُزنت. ما تقرؤه هنا هو بالضبط ما يمكن أن يستشهد به.
          </p>
        </div>
      </div>
      {error && (
        <p className="error" role="alert">
          {error.message}
        </p>
      )}
      <div className="library">
        <aside className="law-list" aria-label="الأنظمة">
          <input
            type="search"
            placeholder="ابحث عن نظام…"
            aria-label="ابحث عن نظام"
            value={lawQuery}
            onChange={(event) => setLawQuery(event.target.value)}
          />
          {laws === null && !error && <p className="status">جارٍ التحميل…</p>}
          <ul>
            {shownLaws.map((item) => (
              <li key={item.name}>
                <button
                  type="button"
                  aria-current={item.name === selected ? "true" : undefined}
                  onClick={() => go("library", { law: item.name })}
                >
                  <span className="law-name">{item.name}</span>
                  <span className="law-meta">
                    <span className={`tier tier-${item.tier}`}>{TIERS[item.tier] ?? item.tier}</span>
                    {item.status !== "in_force" && <span className="badge-superseded">ملغى أو معدّل</span>}
                    <bdi>{item.articles}</bdi> مقطعاً
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
        <section className="law-reader" aria-live="polite">
          {!selected && (
            <div className="empty-reader">
              <p>اختر نظاماً من القائمة لعرض مواده.</p>
              {laws && (
                <p className="hint">
                  في المكتبة <bdi>{laws.length}</bdi> نظاماً و<bdi>{laws.reduce((sum, item) => sum + item.articles, 0)}</bdi>{" "}
                  مقطع مادة.
                </p>
              )}
            </div>
          )}
          {selected && !law && !error && <p className="status">جارٍ تحميل النظام…</p>}
          {law && (
            <>
              <header className="reader-head">
                <div>
                  <h3>{law.name}</h3>
                  <p className="hint">
                    {TIERS[law.tier] ?? law.tier} · <bdi>{law.articles.length}</bdi> مقطعاً
                    {law.source_url && (
                      <>
                        {" · "}
                        <a href={law.source_url} target="_blank" rel="noreferrer">
                          المصدر الرسمي
                        </a>
                      </>
                    )}
                  </p>
                </div>
                <input
                  type="search"
                  placeholder="ابحث في المواد أو اكتب رقم مادة…"
                  aria-label="ابحث في المواد"
                  value={articleQuery}
                  onChange={(event) => setArticleQuery(event.target.value)}
                />
              </header>
              {shownArticles.length === 0 && <p className="empty">لا توجد مادة مطابقة.</p>}
              <ol className="articles">
                {shownArticles.map((article) => (
                  <li key={article.chunk_id}>
                    <h4>
                      {article.label ?? (article.number !== null ? `المادة ${article.number}` : "نص")}
                      {article.chapter && <span className="chapter">{article.chapter}</span>}
                    </h4>
                    <p>{article.text}</p>
                  </li>
                ))}
              </ol>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
