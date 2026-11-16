// UC-3: the memo, one section at a time. The proposed section is an approval card with
// approve / edit / reject. Export stays disabled until every section is approved.
import { useState } from "react";

import { downloadExport } from "../api";
import { DISCLAIMER, label, MEMO_STATUS } from "../labels";
import type { Citation, Decision, Memo, MemoSection, Role } from "../types";
import { AnswerView } from "./AnswerView";

interface Props {
  runId: string;
  memo: Memo;
  role: Role;
  busy: boolean;
  onDecide: (sectionKey: string, decision: Decision, text: string) => void;
  onOpen: (citation: Citation) => void;
}

/** The text of a section as one editable block: its claims, one paragraph each. */
function claimsText(section: MemoSection): string {
  return (section.answer?.claims ?? []).map((claim) => claim.text_ar).join("\n\n");
}

function ApprovalCard({ section, onDecide, onOpen }: { section: MemoSection } & Pick<Props, "onDecide" | "onOpen">) {
  const [panel, setPanel] = useState<"none" | "edit" | "reject">("none");
  const [text, setText] = useState("");

  function open(next: "edit" | "reject") {
    setText(next === "edit" ? claimsText(section) : "");
    setPanel(next);
  }

  function send(decision: Decision) {
    onDecide(section.key, decision, text.trim());
    setPanel("none");
  }

  return (
    <div className="card approval" data-testid="memo-card">
      <h3>{section.title}</h3>
      {section.answer && <AnswerView answer={section.answer} grouped={false} onOpen={onOpen} />}
      {panel === "none" && (
        <div className="actions">
          <button type="button" className="primary" onClick={() => onDecide(section.key, "approved", "")}>
            اعتماد
          </button>
          <button type="button" onClick={() => open("edit")}>
            تعديل
          </button>
          <button type="button" className="danger" onClick={() => open("reject")}>
            رفض
          </button>
        </div>
      )}
      {panel === "edit" && (
        <div className="panel">
          <label htmlFor="edit-text">نص القسم بعد التعديل (سيُعتمد القسم بهذا النص)</label>
          <textarea id="edit-text" rows={8} maxLength={20000} value={text} onChange={(event) => setText(event.target.value)} />
          <div className="actions">
            <button type="button" className="primary" disabled={!text.trim()} onClick={() => send("edited")}>
              اعتماد النص المعدَّل
            </button>
            <button type="button" onClick={() => setPanel("none")}>
              إلغاء
            </button>
          </div>
        </div>
      )}
      {panel === "reject" && (
        <div className="panel">
          <label htmlFor="reject-note">ملاحظة للوكيل عن سبب الرفض (اختيارية)</label>
          <textarea id="reject-note" rows={3} maxLength={1000} value={text} onChange={(event) => setText(event.target.value)} />
          <div className="actions">
            <button type="button" className="danger" onClick={() => send("rejected")}>
              تأكيد الرفض وإعادة الصياغة
            </button>
            <button type="button" onClick={() => setPanel("none")}>
              إلغاء
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export function MemoView({ runId, memo, role, busy, onDecide, onOpen }: Props) {
  const [exportFailed, setExportFailed] = useState(false);
  const isLawyer = role === "lawyer"; // only a lawyer decides on sections and exports
  const approved = memo.sections.filter((section) => section.status === "approved");
  const allApproved = approved.length === memo.sections.length;
  const proposed = memo.sections.find((section) => section.status === "proposed");

  function exportMemo() {
    setExportFailed(false);
    downloadExport(runId).catch(() => setExportFailed(true));
  }

  return (
    <div className="memo">
      <p data-testid="memo-progress">
        اعتُمد <bdi>{approved.length}</bdi> من <bdi>{memo.sections.length}</bdi> أقسام
      </p>
      <ol className="steps">
        {memo.sections.map((section, index) => (
          <li key={section.key} className={section.status} aria-current={index === memo.current ? "step" : undefined}>
            {section.title} <span className="tag">{label(MEMO_STATUS, section.status)}</span>
          </li>
        ))}
      </ol>

      {proposed && !busy && isLawyer && <ApprovalCard section={proposed} onDecide={onDecide} onOpen={onOpen} />}
      {busy && <p role="status">جارٍ صياغة القسم التالي…</p>}

      {approved.map((section) => (
        <details key={section.key} className="card">
          <summary>{section.title} — معتمد</summary>
          {section.edited_text !== null ? (
            <p className="edited">{section.edited_text}</p>
          ) : (
            section.answer && <AnswerView answer={section.answer} grouped={false} onOpen={onOpen} />
          )}
        </details>
      ))}

      <div className="actions">
        <button
          type="button"
          className="primary"
          disabled={!allApproved || !isLawyer}
          aria-describedby="export-hint"
          onClick={exportMemo}
        >
          تصدير DOCX
        </button>
        <span id="export-hint" className="hint">
          {!isLawyer
            ? "الاعتماد والتصدير متاحان للمحامي فقط."
            : allApproved
              ? "كل الأقسام معتمدة؛ المذكرة جاهزة للتصدير."
              : "يُتاح التصدير بعد اعتماد كل الأقسام."}
        </span>
      </div>
      {exportFailed && (
        <p className="banner warn" role="alert">
          تعذّر تصدير المذكرة. أعد المحاولة.
        </p>
      )}
      <p className="disclaimer" data-testid="disclaimer">
        {DISCLAIMER}
      </p>
    </div>
  );
}
