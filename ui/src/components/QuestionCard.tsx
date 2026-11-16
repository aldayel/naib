// The ask_lawyer card: the agent paused and asks the lawyer a question. The lawyer picks
// one of the offered choices or types a free answer; either one resumes the run.
import { useState, type FormEvent } from "react";

import type { PendingQuestion } from "../types";

interface Props {
  pending: PendingQuestion;
  busy: boolean;
  onAnswer: (answer: string) => void;
}

const MAX_ANSWER = 2000; // same limit as the backend (AnswerRequest)

export function QuestionCard({ pending, busy, onAnswer }: Props) {
  const [text, setText] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) onAnswer(text.trim());
  }

  return (
    <div className="card question" data-testid="question-card">
      <h3>سؤال من الوكيل للمحامي</h3>
      <p className="summary">{pending.question}</p>
      {pending.options && pending.options.length > 0 && (
        <div className="actions" role="group" aria-label="خيارات الإجابة">
          {pending.options.map((option) => (
            <button key={option} type="button" disabled={busy} onClick={() => onAnswer(option)}>
              {option}
            </button>
          ))}
        </div>
      )}
      <form onSubmit={submit}>
        <label htmlFor="free-answer">أو اكتب إجابتك</label>
        <input
          id="free-answer"
          type="text"
          maxLength={MAX_ANSWER}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="primary" disabled={busy || !text.trim()}>
          إرسال الإجابة
        </button>
      </form>
    </div>
  );
}
