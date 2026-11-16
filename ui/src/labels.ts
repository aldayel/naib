// Arabic wording for the codes the backend sends (use cases, tools, labels, outcomes,
// gate failure reasons). A code with no entry is shown as it is, so nothing is hidden.
import type { UseCase } from "./types";

/** Fallback for a memo page with no drafted section yet (rule 7 of CLAUDE.md). */
export const DISCLAIMER = "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي";

export const USE_CASES: { value: UseCase; label: string; inputLabel: string }[] = [
  { value: "UC-1", label: "سؤال بحثي", inputLabel: "السؤال القانوني" },
  { value: "UC-2", label: "ملخص قضية", inputLabel: "وقائع النزاع" },
  { value: "UC-3", label: "مسودة مذكرة", inputLabel: "موقف المحامي وطلباته" },
];

export const TOOLS: Record<string, string> = {
  search_law: "بحث في الأنظمة",
  get_article: "جلب نص مادة",
  search_judgments: "بحث في الأحكام",
  get_judgment: "جلب حكم",
  judgments_citing: "أحكام استشهدت بمادة",
  compute_deadline: "حساب مدة نظامية",
  ask_lawyer: "سؤال للمحامي",
};

/** Headings of a UC-2 brief, in display order. */
export const BRIEF_SECTIONS: [string, string][] = [
  ["facts", "الوقائع الجوهرية"],
  ["laws", "الأنظمة والمواد المنطبقة"],
  ["precedents", "سوابق قضائية مشابهة"],
  ["issues", "المسائل القانونية الرئيسة"],
  ["deadlines", "المدد النظامية"],
];

export const ANSWER_LABELS: Record<string, string> = {
  budget_exhausted: "انتهت ميزانية المهمة",
  all_claims_unverified: "لم يجتز أي ادعاء التحقق من الاستشهادات",
  invalid_final_answer: "الإجابة النهائية لم تطابق الصيغة المطلوبة",
};

export const OUTCOMES: Record<string, string> = {
  accepted: "حُكم للمدعي",
  rejected: "رُفضت الدعوى",
  partial: "حُكم ببعض الطلبات",
  dismissed_jurisdiction: "عدم اختصاص",
  other: "نتيجة أخرى",
  unknown: "النتيجة غير محددة",
};

export const JUDGMENT_SECTIONS: Record<string, string> = {
  summary: "الوصف",
  facts: "الوقائع",
  reasons: "الأسباب",
  ruling: "منطوق الحكم",
};

export const REASONS: Record<string, string> = {
  no_citation: "لا يوجد استشهاد",
  quote_too_short: "الاقتباس أقصر من اللازم",
  quote_not_found_in_source: "الاقتباس غير موجود حرفياً في المصدر",
  source_not_retrieved_in_this_task: "المصدر لم يُسترجع في هذه المهمة",
  deadline_not_from_compute_deadline: "المدة لم تُحسب بأداة حساب المدد",
};

export const MEMO_STATUS: Record<string, string> = {
  pending: "بانتظار الصياغة",
  proposed: "بانتظار قرارك",
  approved: "معتمد",
};

export const ROLES: Record<string, string> = {
  lawyer: "محامٍ",
  student: "طالب (بحث فقط)",
};

/** Arabic wording for a code, or the code itself when we have none. */
export function label(table: Record<string, string>, code: string): string {
  return table[code] ?? code;
}
