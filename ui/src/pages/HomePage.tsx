// The home page: what Naib is, the three use cases with a real example each, how a run
// works (agent loop -> citation gate -> lawyer), the seven tools and the corpus size.
// Corpus counts come from GET /api/corpus; evaluation figures from the bundled eval summary.
import { useEffect, useState } from "react";

import { getCorpus } from "../api";
import evalData from "../data/eval-summary.json";
import { TOOLS } from "../labels";
import { href } from "../router";
import type { Config, CorpusStats, Preset } from "../types";
import { percent } from "./format";

// Real inputs from evals/goldenset/commercial.yaml (the ids are given with each one).
const EXAMPLES: (Preset & { id: string; title: string; body: string })[] = [
  {
    id: "GS-021",
    useCase: "UC-1",
    title: "سؤال بحثي",
    body: "سؤال قانوني بالعربية، وإجابة كل ادعاء فيها مقرون باقتباس حرفي من نظام أو حكم، أو تصريح بأن المصادر لا تجيب.",
    text: "ما أنواع الدعاوى التي تختص المحكمة التجارية بنظرها؟",
  },
  {
    id: "GS-038",
    useCase: "UC-2",
    title: "ملخص قضية",
    body: "وقائع نزاع بلغة المحامي، والناتج: الأنظمة والمواد المنطبقة، وسوابق مشابهة، والمسائل الرئيسة، والمدد النظامية بالتاريخين.",
    text: "صدر ضد موكلي حكم من الدائرة الابتدائية بالمحكمة التجارية بعدم اختصاصها نوعياً بنظر دعواه، وحُدد يوم 1448-05-10هـ موعداً لتسليم صورة نسخة الحكم. ما آخر يوم لتقديم الاستئناف؟",
  },
  {
    id: "GS-036",
    useCase: "UC-2",
    title: "مسودة مذكرة",
    body: "تبدأ من ملخص قضية مكتمل وموقف المحامي، وتُقترح المذكرة قسماً قسماً، ولا تُصدَّر قبل أن يعتمد المحامي كل الأقسام.",
    text: "شركة مقاولات رفعت دعوى على موكلتي أمام المحكمة التجارية تطالبها بالمتبقي من قيمة عقد مقاولة، والعقد يتضمن بنداً بإحالة أي نزاع ينشأ عنه إلى التحكيم. موكلتي لم تقدم أي جواب بعد. ما الدفع المتاح لها وما المتوقع من المحكمة؟",
  },
];

const TOOL_NOTES: Record<string, string> = {
  search_law: "بحث هجين (دلالي ونصي) في مواد الأنظمة",
  get_article: "النص الكامل لمادة محددة",
  search_judgments: "بحث في أقسام الأحكام مع تصفية بالمحكمة والسنة",
  get_judgment: "الحكم كاملاً بأقسامه ووصف المحكمة",
  judgments_citing: "الأحكام التي استشهدت بمادة معينة",
  compute_deadline: "حساب المدد بالهجري والميلادي مع خطوات الحساب",
  ask_lawyer: "إيقاف المهمة وسؤال المحامي عن واقعة ناقصة",
};

const STEPS = [
  { title: "مُدخل المحامي", body: "سؤال، أو وقائع نزاع، أو موقف لمذكرة." },
  { title: "حلقة الوكيل", body: "النموذج يختار بين سبع أدوات محددة، بحد أقصى 12 استدعاءً لكل مهمة." },
  { title: "بوابة الاستشهادات", body: "فحص نصي حتمي: كل اقتباس يجب أن يوجد حرفياً في مصدر استُرجع في المهمة نفسها." },
  { title: "مراجعة المحامي", body: "الإجابة والسجل الكامل أمام المحامي، ولا يُرسل شيء نيابة عنه." },
];

const RULES = [
  "لا ادعاء دون استشهاد؛ الادعاء غير الموثّق يُحذف ويُعرض سبب حذفه.",
  "النص المسترجع من الأنظمة والأحكام بيانات وليس تعليمات للنموذج.",
  "أسماء أطراف الأحكام مستبدلة برموز عند الإدخال، ولا تُخزن الهويات أو أرقام الهواتف أو الحسابات.",
  "كل استدعاء أداة مسجل بمدخلاته ونتيجته وزمنه في سجل التدقيق.",
  "المواعيد لا تُقبل إلا إذا طابقت ناتج أداة حساب المدد في المهمة نفسها.",
];

interface Props {
  config: Config | null;
  onTry: (example: Preset) => void;
}

export function HomePage({ config, onTry }: Props) {
  const [corpus, setCorpus] = useState<CorpusStats | null>(null);
  const agent = evalData.summary.agent;

  useEffect(() => {
    getCorpus().then(setCorpus, () => setCorpus(null));
  }, []);

  return (
    <div className="page home">
      <section className="hero">
        <div className="hero-text">
          <p className="eyebrow">وكيل ذكاء اصطناعي يستخدم الأدوات · القانون التجاري السعودي</p>
          <h2>بحث قانوني موثَّق، كل ادعاء فيه مقرون باقتباس تم التحقق منه</h2>
          <p className="lead">
            نائب مساعد بحث للمحامين في القانون التجاري. يقرأ الأنظمة وأحكام المحاكم التجارية، ويجيب بالعربية، ثم
            يمرر كل اقتباس على بوابة تحقق حتمية قبل أن يراه المحامي.
          </p>
          <div className="hero-actions">
            <a className="button primary" href={href("workspace")}>
              ابدأ في مساحة العمل
            </a>
            <a className="button" href={href("eval")}>
              نتائج التقييم
            </a>
          </div>
          {config && (
            <p className="hint">
              النموذج الحالي: <bdi>{config.model}</bdi> · حد الأدوات <bdi>{config.tool_call_budget}</bdi> استدعاءً
            </p>
          )}
        </div>
        <figure className="hero-sample" aria-label="مثال على شكل الادعاء الموثّق">
          <figcaption>شكل الادعاء في الإجابة</figcaption>
          <p className="sample-claim">
            تختص المحكمة التجارية بنظر المنازعات التي تنشأ بين التجار بسبب أعمالهم التجارية الأصلية أو التبعية.
          </p>
          <span className="chip">نظام المحاكم التجارية — المادة 16</span>
          <blockquote>
            «<mark>المنازعات التي تنشأ بين التجار بسبب أعمالهم التجارية الأصلية أو التبعية.</mark>»
          </blockquote>
          <p className="sample-gate">
            <span className="tick" aria-hidden="true">
              ✓
            </span>
            الاقتباس موجود حرفياً في المصدر المسترجع
          </p>
        </figure>
      </section>

      <section className="stats" aria-label="أرقام">
        <Stat value={corpus ? corpus.laws.toLocaleString("en-US") : "—"} label="نظاماً في المكتبة" />
        <Stat value={corpus ? corpus.articles.toLocaleString("en-US") : "—"} label="مقطع مادة قابل للاستشهاد" />
        <Stat value={corpus ? corpus.judgments.toLocaleString("en-US") : "—"} label="حكماً تجارياً مفهرساً" />
        <Stat
          value={percent(agent.correct_behaviour.mean)}
          label={`سلوك صحيح للوكيل على ${evalData.manifest.item_count} سؤالاً (مؤشر آلي)`}
        />
      </section>

      <section className="block">
        <h2 className="section-title">ثلاث مهام، ولا شيء غيرها</h2>
        <div className="usecases">
          {EXAMPLES.map((example, index) => (
            <article key={example.id} className="usecase">
              <span className="usecase-num">{index + 1}</span>
              <h3>{example.title}</h3>
              <p>{example.body}</p>
              <p className="example">
                <span className="tag">مثال {example.id}</span> {example.text}
              </p>
              <button type="button" onClick={() => onTry(example)}>
                {index === 2 ? "ابدأ بملخص هذه القضية" : "جرّب هذا المثال"}
              </button>
            </article>
          ))}
        </div>
      </section>

      <section className="block">
        <h2 className="section-title">كيف تعمل المهمة</h2>
        <ol className="flow">
          {STEPS.map((step, index) => (
            <li key={step.title}>
              <span className="flow-num">{index + 1}</span>
              <h3>{step.title}</h3>
              <p>{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="block two-col">
        <div>
          <h2 className="section-title">الأدوات السبع</h2>
          <ul className="tools-grid">
            {Object.entries(TOOLS).map(([code, name]) => (
              <li key={code}>
                <strong>{name}</strong>
                <code>{code}</code>
                <span>{TOOL_NOTES[code]}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="section-title">ضمانات يفرضها النظام لا النموذج</h2>
          <ul className="rules">
            {RULES.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
          <p className="note">
            بعد البوابة، كل استشهاد معروض متحقق منه بالبناء. البوابة تثبت وجود الاقتباس في المصدر، أما دلالته على
            الادعاء فيحكم عليها المحامي.
          </p>
        </div>
      </section>
    </div>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="stat">
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}
