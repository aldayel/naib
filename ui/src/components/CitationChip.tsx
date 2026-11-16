// A citation shown as a clickable chip, and the shared one-line description of a source
// (law name + article, or case number/year + court + outcome). Used by the answer and the viewer.
import { JUDGMENT_SECTIONS, label, OUTCOMES } from "../labels";
import type { Citation, SourceRef } from "../types";

/** One line that identifies a source. Numbers sit in <bdi> so RTL text does not reorder them. */
export function SourceTitle({ source }: { source: SourceRef }) {
  if (source.source_type === "law") {
    return (
      <>
        {source.law_name ?? "نظام"}
        {source.article_number !== null && (
          <>
            {" — المادة "}
            <bdi>{source.article_number}</bdi>
          </>
        )}
        {source.status === "superseded" && <span className="badge-superseded">نظام ملغى</span>}
      </>
    );
  }
  return (
    <>
      {"القضية "}
      <bdi>{source.case_number ?? "؟"}</bdi>
      {source.year_ah && (
        <>
          {" / "}
          <bdi>{source.year_ah}</bdi>
          {"هـ"}
        </>
      )}
      {source.court && <> · {source.court}</>}
      {source.section && <> · {label(JUDGMENT_SECTIONS, source.section)}</>}
      {source.outcome && <> · {label(OUTCOMES, source.outcome)}</>}
    </>
  );
}

interface Props {
  citation: Citation;
  onOpen: (citation: Citation) => void;
}

export function CitationChip({ citation, onOpen }: Props) {
  return (
    <button
      type="button"
      className={`chip chip-${citation.source.source_type}`}
      data-testid="citation-chip"
      title="عرض المصدر والاقتباس"
      onClick={() => onOpen(citation)}
    >
      <SourceTitle source={citation.source} />
    </button>
  );
}
