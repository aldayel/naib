// Pane 1: choose the use case, type the input and start a run. The mode toggle
// (agent / fixed workflow) exists only when the backend runs in evaluation mode.
import { useEffect, useRef, useState, type FormEvent } from "react";

import { USE_CASES } from "../labels";
import type { Config, Mode, Preset, Role, RunView, UseCase } from "../types";

const MAX_CHARS = 20000; // same limit as the backend (MAX_INPUT_CHARS)

interface Props {
  config: Config | null;
  role: Role; // a student is not offered the memo (the backend refuses it too)
  useCase: UseCase;
  onUseCase: (useCase: UseCase) => void;
  mode: Mode;
  onMode: (mode: Mode) => void;
  busy: boolean;
  brief: RunView | null; // the completed UC-2 run a memo can be built on
  focusInput: number; // changes when the page wants the textarea focused
  preset: Preset | null; // an example text to put in the box (from the home page)
  onStart: (text: string) => void;
}

export function InputPane({ config, role, useCase, onUseCase, mode, onMode, busy, brief, focusInput, preset, onStart }: Props) {
  // One text per use case, so a question is never sent by mistake as a memo position.
  const [texts, setTexts] = useState<Record<UseCase, string>>({ "UC-1": "", "UC-2": "", "UC-3": "" });
  const textarea = useRef<HTMLTextAreaElement>(null);
  const text = texts[useCase];
  const needsBrief = useCase === "UC-3" && brief === null;
  const inputLabel = USE_CASES.find((item) => item.value === useCase)?.inputLabel ?? "";

  useEffect(() => {
    if (focusInput > 0) textarea.current?.focus();
  }, [focusInput]);

  useEffect(() => {
    if (preset) setTexts((old) => ({ ...old, [preset.useCase]: preset.text }));
  }, [preset]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim() && !busy && !needsBrief) onStart(text.trim());
  }

  return (
    <section className="pane" aria-labelledby="input-title">
      <h2 id="input-title">المُدخل</h2>
      <form onSubmit={submit}>
        <fieldset className="segmented">
          <legend>نوع المهمة</legend>
          {USE_CASES.filter((item) => role === "lawyer" || item.value !== "UC-3").map((item) => (
            <label key={item.value}>
              <input
                type="radio"
                name="use-case"
                checked={useCase === item.value}
                onChange={() => onUseCase(item.value)}
              />
              <span>{item.label}</span>
            </label>
          ))}
        </fieldset>

        {config?.evaluation_mode && useCase !== "UC-3" && (
          <fieldset className="segmented">
            <legend>طريقة التنفيذ (وضع التقييم)</legend>
            <label>
              <input type="radio" name="mode" checked={mode === "agent"} onChange={() => onMode("agent")} />
              <span>الوكيل</span>
            </label>
            <label>
              <input type="radio" name="mode" checked={mode === "baseline"} onChange={() => onMode("baseline")} />
              <span>سير العمل الثابت</span>
            </label>
          </fieldset>
        )}

        {needsBrief ? (
          <p className="note" data-testid="needs-brief">
            مسودة المذكرة تُبنى على ملخص قضية مكتمل. اختر «ملخص قضية» وأدخل وقائع النزاع أولاً، وبعد اكتمال الملخص
            اضغط «صياغة مذكرة من هذا الملخص».
          </p>
        ) : (
          <>
            {useCase === "UC-3" && brief && (
              <p className="note">
                ستُبنى المذكرة على ملخص القضية المكتمل (المهمة <bdi>{brief.id.slice(0, 8)}</bdi>).
              </p>
            )}
            <label htmlFor="main-input">{inputLabel}</label>
            <textarea
              id="main-input"
              ref={textarea}
              rows={10}
              maxLength={MAX_CHARS}
              value={text}
              onChange={(event) => setTexts({ ...texts, [useCase]: event.target.value })}
              aria-describedby="input-hint"
            />
            <p id="input-hint" className="hint">
              <bdi>{text.length}</bdi> من <bdi>{MAX_CHARS}</bdi> حرف
            </p>
            <button type="submit" className="primary" disabled={busy || !text.trim()}>
              {busy ? "جارٍ التنفيذ…" : "تشغيل"}
            </button>
          </>
        )}
      </form>
      {config && (
        <p className="hint">
          النموذج: <bdi>{config.model}</bdi> (<bdi>{config.provider}</bdi>)
        </p>
      )}
    </section>
  );
}
