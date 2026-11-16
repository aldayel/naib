// Small pure helpers that read a run view: which answer is on screen, where a quote
// sits in a source text, and how to word an error in Arabic.
import { ApiError } from "./api";
import type { Citation, Memo, RunView, VerifiedAnswer } from "./types";

/** The memo of a UC-3 run, or null for the other use cases. */
export function memoOf(run: RunView | null): Memo | null {
  const result = run?.result;
  return result && "memo" in result ? result.memo : null;
}

/** The answer being reviewed now: the whole answer, or the memo section waiting for a decision. */
export function answerOf(run: RunView | null): VerifiedAnswer | null {
  const result = run?.result;
  if (!result) return null;
  if ("memo" in result) return result.memo.sections[result.memo.current]?.answer ?? null;
  return result;
}

/**
 * Split a source text into [before, quoted span, after] for highlighting.
 * The backend counts characters the Python way (code points), so we split the text into
 * code points first. If the citation has no positions we search for the quote; if that
 * also fails the middle part is empty and nothing is highlighted.
 */
export function splitAtQuote(text: string, citation: Citation): [string, string, string] {
  const chars = Array.from(text);
  let start = citation.start ?? -1;
  let end = citation.end ?? -1;
  if (start < 0 || end <= start || end > chars.length) {
    const found = citation.quote ? text.indexOf(citation.quote) : -1;
    if (found < 0) return [text, "", ""];
    start = Array.from(text.slice(0, found)).length;
    end = start + Array.from(citation.quote).length;
  }
  return [chars.slice(0, start).join(""), chars.slice(start, end).join(""), chars.slice(end).join("")];
}

export interface UiError {
  message: string;
  detail: string;
}

/** An Arabic message for a failed request, plus the technical detail from the backend. */
export function describeError(error: unknown): UiError {
  if (error instanceof ApiError) {
    const messages: Record<number, string> = {
      401: "رمز الدخول غير صحيح أو انتهت صلاحيته. اضغط «خروج» وأدخل الرمز من جديد.",
      403: "هذا الإجراء متاح للمحامي فقط.",
      404: "العنصر المطلوب غير موجود.",
      409: "حالة المهمة لا تسمح بهذا الإجراء الآن.",
      422: "المُدخل غير مقبول: يجب ألا يكون فارغاً وألا يتجاوز 20000 حرف.",
    };
    return { message: messages[error.status] ?? "حدث خطأ في الخادم.", detail: error.detail };
  }
  return { message: "تعذّر الاتصال بالخادم.", detail: "" };
}
