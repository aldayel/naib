// Pane 3: what the lawyer reads and decides on. Depending on the run it shows the
// ask_lawyer question, a verified answer (UC-1/UC-2) or the memo approval flow (UC-3).
import { memoOf } from "../run";
import type { Citation, Decision, OpenCitation, Role, RunView } from "../types";
import { AnswerView } from "./AnswerView";
import { MemoView } from "./MemoView";
import { QuestionCard } from "./QuestionCard";

interface Props {
  run: RunView | null;
  role: Role;
  busy: boolean;
  onOpenCitation: (open: OpenCitation) => void;
  onAnswer: (answer: string) => void;
  onDecide: (sectionKey: string, decision: Decision, text: string) => void;
  onDraftMemo: () => void;
}

export function AnswerPane({ run, role, busy, onOpenCitation, onAnswer, onDecide, onDraftMemo }: Props) {
  const memo = memoOf(run);
  const answer = run?.result && !("memo" in run.result) ? run.result : null;
  const open = (citation: Citation) => run && onOpenCitation({ runId: run.id, citation });

  return (
    <section className="pane" aria-labelledby="answer-title">
      <h2 id="answer-title">{memo ? "مسودة المذكرة" : "الإجابة"}</h2>
      {!run && <p className="hint">{busy ? "جارٍ العمل على المهمة…" : "ستظهر هنا الإجابة الموثَّقة بعد تشغيل مهمة."}</p>}

      {run?.status === "failed" && (
        <p className="banner warn" role="alert">
          تعذّر إكمال المهمة. <bdi className="detail">{run.error ?? ""}</bdi>
        </p>
      )}

      {run?.status === "paused" && run.pending_question && (
        <QuestionCard pending={run.pending_question} busy={busy} onAnswer={onAnswer} />
      )}

      {run && answer && (
        <>
          <AnswerView answer={answer} grouped={run.use_case === "UC-2"} onOpen={open} />
          {role === "lawyer" && run.use_case === "UC-2" && run.status === "completed" && (
            <button type="button" className="primary" onClick={onDraftMemo}>
              صياغة مذكرة من هذا الملخص
            </button>
          )}
        </>
      )}

      {run && memo && (
        <MemoView runId={run.id} memo={memo} role={role} busy={busy} onDecide={onDecide} onOpen={open} />
      )}
    </section>
  );
}
