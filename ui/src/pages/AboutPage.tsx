// About the project: the architecture as a diagram, the architecture decisions (docs/adr),
// the stack, and the known limits (docs/final-report.md §9 and the data defects in CLAUDE.md).
// Static text: every statement here is taken from those files; keep it in step with them.

const ADRS: { id: string; title: string; status: string; body: string }[] = [
  {
    id: "ADR-001",
    title: "محول واحد لنماذج اللغة",
    status: "مقترح، بانتظار موافقة الأستاذ على المزود",
    body: "واجهة واحدة هي الطريق الوحيد إلى النموذج، والمزود والنموذج يأتيان من متغيرات البيئة. النموذج الأولي يستخدم Gemini.",
  },
  {
    id: "ADR-002",
    title: "وكيل واحد يستخدم الأدوات بحدود صارمة",
    status: "مقبول",
    body: "حلقة وكيل واحدة يختار فيها النموذج الأدوات وترتيبها، وينهي المهمة بأداة finish، والحزام يفرض حدود الأدوات والرموز والزمن.",
  },
  {
    id: "ADR-003",
    title: "نطاق المصادر وتنقيحها",
    status: "مقبول",
    body: "مخزن الأنظمة التجارية مع نظامين جُلبا من هيئة الخبراء، و5,000 حكم تجريبي. المصادر لا تُعدّل أبداً.",
  },
  {
    id: "ADR-004",
    title: "بوابة استشهادات حتمية",
    status: "مقبول",
    body: "لا يصل شيء إلى المحامي دون أن يمر بالبوابة. الاستشهاد يسمي مصدره بمعرّفه، والاقتباس يجب أن يوجد حرفياً فيه.",
  },
  {
    id: "ADR-005",
    title: "الاستقلالية والاعتماد لكل مهمة",
    status: "مقبول",
    body: "البحث يعمل حتى النهاية في بيئة قراءة فقط، والملخص قد يتوقف لسؤال المحامي، والمذكرة تُعتمد قسماً قسماً.",
  },
  {
    id: "ADR-006",
    title: "بنية محلية لمستأجر واحد",
    status: "مقبول",
    body: "قاعدة PostgreSQL 16 واحدة مع pgvector تحفظ الأنظمة والأحكام وشبكة الاستشهادات والمهام وسجل التدقيق والاعتمادات.",
  },
  {
    id: "ADR-007",
    title: "استرجاع هجين وشبكة استشهادات",
    status: "مقبول",
    body: "بحث نصي على النص المطبّع مدموج مع بحث دلالي (e5) بدمج الرتب المتبادل، وشبكة تربط الأحكام بالمواد التي تستشهد بها.",
  },
  {
    id: "ADR-008",
    title: "التقييم أولاً",
    status: "مقبول",
    body: "مجموعة ذهبية من 44 سؤالاً بحقيقة مأخوذة من المصدر، ومقارنة الوكيل بسير عمل ثابت بالفهرس والنموذج نفسيهما.",
  },
  {
    id: "ADR-009",
    title: "إعادة ترتيب القراءة واستبدال الأسماء",
    status: "مقبول",
    body: "إعادة بناء ترتيب الأسطر من هندسة الصفحة دون نموذج، واستبدال أسماء الأطراف برموز بقواعد محددة.",
  },
  {
    id: "ADR-010",
    title: "سد ثغرات الأنظمة من هيئة الخبراء",
    status: "مقبول",
    body: "جلب نظامين غير موجودين في المخزن من laws.boe.gov.sa مرة واحدة، بتحقق TLS وقواعد تهذيب في الطلبات.",
  },
];

const STACK: [string, string][] = [
  ["الخادم", "Python 3.11 · FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic"],
  ["قاعدة البيانات", "PostgreSQL 16 + pgvector"],
  ["الاسترجاع", "بحث نصي (simple) + intfloat/multilingual-e5-large · دمج RRF"],
  ["النموذج", "محول واحد · Gemini في النموذج الأولي"],
  ["الواجهة", "React 18 · Vite · TypeScript · عربية من اليمين إلى اليسار"],
  ["الاختبار", "pytest · Playwright · ruff · mypy"],
];

const LIMITS = [
  "نموذج واحد وتكرار واحد و44 سؤالاً في مجال واحد؛ لا تُعمم النتائج.",
  "المؤشر الآلي يكافئ الاستشهاد بالمصدر المتوقع؛ إجابة صحيحة من مصدر آخر تُحسب خطأ.",
  "تصنيف نتائج الأحكام وشبكة الاستشهادات قائمان على قواعد، وتحقق منهما على عينات صغيرة فقط.",
  "استبدال الأسماء بالقواعد غير كامل، وقد تبقى بعض الأسماء.",
  "نصوص PDF تُستخرج بأشكال العرض العربية وبترتيب بصري معكوس؛ يُطبّع النص ويُعاد ترتيبه ويُتحقق منه.",
  "سنوات أسماء الملفات غير موثوقة؛ السنة تؤخذ من ترويسة الحكم.",
  "اللائحة التنفيذية لنظام المحاكم التجارية ليست ضمن المصادر.",
  "نجاح المهمة بالتقييم البشري (مقيّمان) لم يكتمل بعد.",
];

export function AboutPage() {
  return (
    <div className="page about">
      <div className="page-head">
        <div>
          <h2 className="page-title">عن المشروع</h2>
          <p className="page-lead">
            نائب مشروع مقرر SWE 485 (هندسة البرمجيات المتقدمة بالذكاء الاصطناعي) في جامعة الملك سعود: مساعد بحث عربي
            للقانون التجاري السعودي، مبني وكيلاً يستخدم الأدوات داخل حزام يفرض الحدود ويتحقق من كل استشهاد.
          </p>
        </div>
      </div>

      <section className="block first">
        <h3 className="section-title">البنية</h3>
        <div className="arch" role="img" aria-label="مخطط البنية: الواجهة، ثم الواجهة البرمجية، ثم حزام الوكيل مع النموذج والأدوات وبوابة الاستشهادات، ثم قاعدة البيانات">
          <div className="arch-row">
            <Box title="الواجهة" body="React · صفحة عربية واحدة بعدة صفحات" tone="ui" />
          </div>
          <Arrow text="HTTP + بث مباشر للأحداث (SSE)" />
          <div className="arch-row">
            <Box title="الواجهة البرمجية" body="FastAPI · رموز الدخول · المهام والاعتمادات والتصدير" tone="api" />
          </div>
          <Arrow text="" />
          <div className="arch-core">
            <Box title="محول النموذج" body="complete(messages, tools, budget)" tone="llm" />
            <span className="arch-link" aria-hidden="true">
              ⇄
            </span>
            <div className="arch-harness">
              <h4>حزام الوكيل</h4>
              <p>حلقة واحدة · حد 12 أداة · حد الرموز والزمن · كل استدعاء يُسجل</p>
              <div className="arch-tools">
                {[
                  "search_law",
                  "get_article",
                  "search_judgments",
                  "get_judgment",
                  "judgments_citing",
                  "compute_deadline",
                  "ask_lawyer",
                ].map((tool) => (
                  <code key={tool}>{tool}</code>
                ))}
              </div>
            </div>
            <span className="arch-link" aria-hidden="true">
              ←
            </span>
            <Box title="بوابة الاستشهادات" body="مطابقة حرفية بعد التطبيع · لا يمر غير الموثّق" tone="gate" />
          </div>
          <Arrow text="الأدوات تقرأ فقط" />
          <div className="arch-row">
            <Box
              title="PostgreSQL + pgvector"
              body="مواد الأنظمة · أقسام الأحكام · شبكة الاستشهادات · المهام · سجل التدقيق · الاعتمادات"
              tone="db"
            />
          </div>
        </div>
      </section>

      <section className="block">
        <h3 className="section-title">قرارات البنية (ADR)</h3>
        <div className="adr-grid">
          {ADRS.map((adr) => (
            <article key={adr.id} className="adr">
              <header>
                <bdi className="code">{adr.id}</bdi>
                <span className={`pill ${adr.status === "مقبول" ? "ok" : "warn"}`}>{adr.status}</span>
              </header>
              <h4>{adr.title}</h4>
              <p>{adr.body}</p>
            </article>
          ))}
        </div>
        <p className="hint">
          النص الكامل لكل قرار في <bdi className="code">docs/adr/</bdi>.
        </p>
      </section>

      <section className="block two-col">
        <div>
          <h3 className="section-title">التقنيات</h3>
          <dl className="stack">
            {STACK.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>
                  <bdi>{value}</bdi>
                </dd>
              </div>
            ))}
          </dl>
        </div>
        <div>
          <h3 className="section-title">حدود معروفة</h3>
          <ul className="limits">
            {LIMITS.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
          <p className="hint">
            التفاصيل في <bdi className="code">docs/final-report.md</bdi>، واستخدام الذكاء الاصطناعي في بناء المشروع مسجل
            في <bdi className="code">AI_USE_DISCLOSURE.md</bdi>.
          </p>
        </div>
      </section>
    </div>
  );
}

function Box({ title, body, tone }: { title: string; body: string; tone: string }) {
  return (
    <div className={`arch-box ${tone}`}>
      <h4>{title}</h4>
      <p>{body}</p>
    </div>
  );
}

function Arrow({ text }: { text: string }) {
  return (
    <div className="arch-arrow">
      <span aria-hidden="true">↓</span>
      {text && <small>{text}</small>}
    </div>
  );
}
