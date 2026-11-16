// One verified answer: state banners, the summary, claims with citation chips, the
// deadlines table, open questions and the disclaimer. Used for UC-1, UC-2 and memo sections.
// It never shows "unsupported" claims; those belong to the trace pane.
import { ANSWER_LABELS, BRIEF_SECTIONS, label } from "../labels";
import type { Citation, Claim, VerifiedAnswer } from "../types";
import { CitationChip } from "./CitationChip";

interface Props {
  answer: VerifiedAnswer;
  grouped: boolean; // true for a UC-2 brief: claims go under their section headings
  onOpen: (citation: Citation) => void;
}

function ClaimList({ claims, onOpen }: { claims: Claim[]; onOpen: (citation: Citation) => void }) {
  return (
    <ol className="claims">
      {claims.map((claim, index) => (
        <li key={index} data-testid="claim">
          <p>{claim.text_ar}</p>
          <div className="chips">
            {claim.citations.map((citation, chipIndex) => (
              <CitationChip key={chipIndex} citation={citation} onOpen={onOpen} />
            ))}
            {claim.uncited_reason && (
              <span className="tag">
                {claim.uncited_reason === "lawyer_input" ? "من إفادة المحامي — دون استشهاد" : claim.uncited_reason}
              </span>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

export function AnswerView({ answer, grouped, onOpen }: Props) {
  const known = new Set(BRIEF_SECTIONS.map(([key]) => key));
  const ungrouped = grouped ? answer.claims.filter((claim) => !known.has(claim.section ?? "")) : answer.claims;

  return (
    <div className="answer">
      {answer.label && (
        <p className="banner warn" data-testid="answer-label">
          {label(ANSWER_LABELS, answer.label)}
        </p>
      )}
      {answer.answer_type === "not_found" && (
        <p className="banner" data-testid="not-found">
          لم يُعثر في المصادر
        </p>
      )}
      {answer.answer_type === "needs_clarification" && <p className="banner">تحتاج المسألة إلى توضيح من المحامي</p>}

      <h3>الملخص</h3>
      <p className="summary">{answer.summary_ar}</p>
      <p className="hint">هذا ملخص موجز؛ السند في الادعاءات الموثَّقة أدناه.</p>

      {grouped &&
        BRIEF_SECTIONS.map(([key, title]) => {
          const claims = answer.claims.filter((claim) => claim.section === key);
          return claims.length === 0 ? null : (
            <section key={key}>
              <h3>{title}</h3>
              <ClaimList claims={claims} onOpen={onOpen} />
            </section>
          );
        })}
      {ungrouped.length > 0 && (
        <section>
          <h3>الادعاءات الموثَّقة</h3>
          <ClaimList claims={ungrouped} onOpen={onOpen} />
        </section>
      )}

      {answer.deadlines.length > 0 && (
        <section>
          <h3>المواعيد النظامية</h3>
          <table>
            <thead>
              <tr>
                <th scope="col">الموعد</th>
                <th scope="col">التاريخ الهجري</th>
                <th scope="col">التاريخ الميلادي</th>
              </tr>
            </thead>
            <tbody>
              {answer.deadlines.map((deadline, index) => (
                <tr key={index}>
                  <td>{deadline.label_ar}</td>
                  <td>
                    <bdi>{deadline.due_date_hijri}</bdi>
                  </td>
                  <td>
                    <bdi>{deadline.due_date_gregorian}</bdi>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {answer.open_questions_ar.length > 0 && (
        <section>
          <h3>أسئلة مفتوحة للمحامي</h3>
          <ul>
            {answer.open_questions_ar.map((question, index) => (
              <li key={index}>{question}</li>
            ))}
          </ul>
        </section>
      )}

      <p className="disclaimer" data-testid="disclaimer">
        {answer.disclaimer}
      </p>
    </div>
  );
}
