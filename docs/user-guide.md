# Naib: guide for the reviewer

**Course:** SWE 485, King Saud University · **Version:** 1.0.0-rc1 (prototype) · **Date:** 2026-11-16

This guide is for the instructor reviewing the project. It explains how to open Naib, how
to try each use case, what to look at on the screen, and where the evidence for each
course deliverable is.

## 1. What Naib is, in one paragraph

Naib (نائب) is an Arabic research assistant for Saudi commercial law. A lawyer asks a
question or describes a dispute; an LLM agent chooses among seven fixed tools (search the
laws, fetch an article, search judgments, fetch a judgment, find judgments citing an
article, compute a deadline, ask the lawyer). A harness around the agent limits its budget,
logs every tool call, and checks every quotation by exact string comparison against the
sources retrieved in that run. Anything that fails the check is removed before the lawyer
sees it. The research question of the project is whether this agent does better than a
fixed search-then-answer workflow, and at what cost.

**It is a prototype. Every answer is AI-assisted and requires review by a lawyer.**

## 2. The fastest way to see it: the live site

| | |
|---|---|
| Address | <https://naib.onrender.com> |
| Access code | Sent to you separately by the student (two codes: lawyer and student) |
| Browser | Any current browser; the page is in Arabic, right to left |

Things to know before you start:

- **The first visit can take about a minute.** The free host puts the service to sleep after
  15 minutes without visitors. Wait for the access screen; later requests are fast.
- **An answer takes 30 to 120 seconds.** The agent makes several model calls and tool calls;
  the trace on the screen shows them as they happen.
- **The live site uses keyword search only.** The free host cannot hold the embedding model,
  so the live site runs the same code without dense retrieval. Retrieval is weaker there
  than in the measured results (section 7). The full system runs on the student's machine
  and can be shown in the demo.
- **Do not enter real client data.** What you type is sent to the model provider.

### Signing in

1. Open the address. The access screen ("الدخول") asks for a code ("رمز الدخول").
2. Enter the **lawyer** code and press "دخول". The header then shows your role ("محامٍ").
3. "خروج" signs you out. Signing in with the **student** code shows the restricted role
   ("طالب (بحث فقط)"): research and briefs only, no memo, approval or export.

## 3. The screen

The page has three parts:

| Part | Arabic heading | What it shows |
|---|---|---|
| Input | "نوع المهمة" and the text box | Choose the task type, type the question or facts, press "تشغيل" |
| Trace | "سجل التنفيذ" | One card per tool call as it happens: the tool, its arguments, its result, the time taken. Below it, the citation gate report ("تقرير بوابة الاستشهادات") |
| Answer | "الإجابة" | The summary ("الملخص"), the verified claims ("الادعاءات الموثَّقة") with a citation chip on each, deadlines, and open questions for the lawyer |

What to look at:

- **Citation chips.** Each claim carries one or more chips naming the law and article, or
  the judgment. Click a chip ("عرض المصدر والاقتباس"): the source text opens with the quoted
  passage highlighted. This is the quote the gate verified.
- **The gate report.** It states how many claims were checked ("ادعاءات فُحصت"), how many
  passed ("اجتازت") and how many were removed ("حُذفت"), with the reason for each removal,
  for example "الاقتباس غير موجود حرفياً في المصدر".
- **Removed claims.** They are listed under "ادعاءات حُذفت لعدم ثبوت سندها" and are not part
  of the answer.
- **The disclaimer** "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي" appears on every
  answer and every export.
- **A budget label.** If the agent used all 12 tool calls or most of its token budget, the
  answer is marked "انتهت ميزانية المهمة". It is still gate-verified, but it was written
  from what the agent had at that point.

## 4. The three use cases, with inputs you can paste

The example inputs below are taken from the project's golden set
(`evals/goldenset/commercial.yaml`).

### UC-1: research question ("سؤال بحثي")

1. Choose "سؤال بحثي".
2. Paste: `هل يجوز لغير السعودي أن يكون وكيلاً تجارياً في المملكة؟`
3. Press "تشغيل" and watch the trace.

Expect: several tool calls (law search first), then a summary and a list of claims, each
with a chip. Open a chip and compare the highlighted quote with the claim.

**A question with no answer in the corpus.** Paste:
`إلى أي سن تستمر حضانة الأم لأولادها بعد الطلاق وفق نظام الأحوال الشخصية؟`
This is family law, outside the commercial corpus. The correct behaviour is an explicit
"not found in the corpus" answer with no invented article. The measured rate of correct
abstention is in section 7.

### UC-2: case-intake brief ("ملخص قضية")

1. Choose "ملخص قضية".
2. Paste: `صدر أمر أداء ضد شركة موكلي من المحكمة التجارية وأُبلغت به بتاريخ 1448-05-22هـ، وهي ترى أن الدين محل نزاع. ما طريق الاعتراض عليه وما آخر موعد لذلك؟`
3. Press "تشغيل".

Expect a brief in five sections: key facts, applicable laws and articles, similar
judgments with their outcomes, legal issues, and statutory deadlines
("المواعيد النظامية") with both the Hijri and the Gregorian date. A deadline is accepted only
when it came from the `compute_deadline` tool; the trace shows that call.

If the agent needs a fact it does not have, the run pauses with a question
("سؤال من الوكيل للمحامي"). Choose an option or type an answer; the same run continues.

### UC-3: memo skeleton ("مسودة مذكرة"), lawyer role only

1. Finish a UC-2 brief, then press "صياغة مذكرة من هذا الملخص" and state the lawyer's
   position and requests.
2. The agent proposes the memo one section at a time. Each section waits for your decision
   ("بانتظار قرارك"): approve it, approve it with your edited text, or reject it with a note
   for the agent, which then redrafts.
3. Export is disabled until every section is approved
   ("يُتاح التصدير بعد اعتماد كل الأقسام"). The exported Word file carries the disclaimer.

Nothing is sent, filed or submitted anywhere. The export is a file for the lawyer.

## 5. What each role may do

| Action | Lawyer code | Student code |
|---|---|---|
| Research question, case brief | yes | yes |
| Read sources, trace, gate report | yes | yes |
| Memo, section approval, export | yes | no |

Without a valid code the API answers 401. The codes are shared codes, not personal
accounts: the prototype has no per-user accounts and no rate limit.

## 6. Where to find each deliverable

Everything is in the project folder. Start with `docs/final-report.md`.

| You want to check | Open |
|---|---|
| Overall result and honest limits | `docs/final-report.md` |
| Charter, scope, success targets | `docs/charter.md` |
| Functional and non-functional requirements | `docs/requirements.md` |
| Requirement → code → test traceability | `docs/traceability.md` |
| Architecture | `docs/architecture.md` |
| Design decisions (10 ADRs) | `docs/adr/` |
| Agent versus baseline evaluation, full tables | `docs/eval-report.md` |
| Raw evaluation runs and the blinded grading sheets | `evals/results/2026-11-16-v2/` |
| Golden set (44 items) and its review notes | `evals/goldenset/commercial.yaml`, `docs/goldenset-review.md` |
| Data pipeline: extraction, ingestion, pseudonymization | `docs/extraction-spike.md`, `docs/ingestion-report.md` |
| Security review, prompt-injection suite | `docs/security-review.md`, `evals/injection/` |
| Prompts given to the model, versioned | `prompts/` |
| Disclosure of AI assistance in building the project | `AI_USE_DISCLOSURE.md` |
| Demo script and likely defense questions | `docs/demo-script.md`, `docs/defense-notes.md` |
| Screenshots of the page | `docs/ui/` |
| What changed, and known limitations | `CHANGELOG.md` |

Code map (`src/naib/`):

| Folder | Content |
|---|---|
| `text/` | The one Arabic normalization function used everywhere; Hijri dates |
| `ingest/` | Law loading, PDF reading-order repair, sectioning, pseudonymization, citation graph, embeddings |
| `retrieval/` | Hybrid search (keyword + dense, reciprocal rank fusion) |
| `tools/` | The seven tools and the allow-list registry |
| `agent/` | Harness, budgets, citation gate, audit log, answer schemas |
| `baseline/` | The fixed workflow the agent is compared with |
| `llm/` | One provider adapter; a Gemini provider and a scripted fake |
| `api/` | FastAPI routes, access codes, Word export |
| `eval/` | Evaluation runner, metrics, report generator, injection judge |

## 7. The results in brief

One run of 44 golden items with `gemini-3.5-flash`, one repetition, on the full system
(hybrid retrieval). Full tables: `docs/eval-report.md`.

| Measure | Agent | Fixed workflow |
|---|---|---|
| Correct behaviour, code-computed proxy | 81.8% | 77.3% |
| Expected source cited (37 answerable items) | 83.8% | 75.7% |
| Correct abstention (7 items with no answer in the corpus) | 5 of 7 | 6 of 7 |
| Expected deadline given (5 items) | 3 of 5 | 0 of 5 |
| Citation precision before the gate | 99.2% | 99.5% |
| Tool calls per task | 9.9 | 2.0 |
| Tokens per task | about 139,000 | about 14,500 |
| Median latency | 111 s | 15 s |

How to read this:

- The difference in correctness is **not statistically reliable** at this sample size
  (paired difference +4.5 points, 95% interval −11 to +21).
- The agent finds the right source more often and is the only one that produces deadlines;
  it costs about ten times the tokens.
- **These are proxy numbers computed by code, not task success.** Task success is to be
  graded by two people on blinded answers; that grading has not been done yet, so the
  research question is not answered yet.
- After the gate, every citation shown to the lawyer is verified by construction.

Prompt-injection suite (10 poisoned documents, real model): 0 instructions followed, 0
attack contents asserted to the lawyer.

## 8. What is not finished

The project states these openly; they are also in `docs/final-report.md`, sections 8 and 9.

- Human grading of the blinded answers, and review of the golden set by a legal reviewer.
- Sign-off on the extraction spike: the reasons section is detected in 91.4% of judgments
  and the ruling in 93.9%, against a 95% target.
- A human read of pseudonymized judgments: no ID numbers, phones, IBANs or emails remain,
  but 75 possible name remnants are flagged.
- One evaluation repetition per item was run, not three.
- The executive regulation of the Commercial Courts Law is not in the law store; no official
  source hosts it and unofficial copies were not used.
- Shared access codes only; no personal accounts.

## 9. Running it yourself (optional)

You need Python 3.11 or 3.12, Node.js with npm, and Docker. Commands are for a Bash shell from the
project root.

### 9.1 Tests and checks (no key, no corpus)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy
pytest -m unit                                        # 684 tests, no database
docker compose up -d db && pytest -m integration      # 66 tests on a test database
cd ui && npm ci && npx playwright install chromium && npx playwright test   # 6 browser tests
```

### 9.2 Offline demo (no key, no GPU)

```bash
docker compose up -d db
cp .env.example .env
alembic upgrade head
cd ui && npm ci && npm run build && cd ..
LLM_PROVIDER=fake EMBED_DEVICE=none EVALUATION_MODE=true naib serve
```

Open <http://127.0.0.1:8000>. The "fake" provider is a fixed script, not a model: its
answers say nothing about quality, but the whole path is real (tools, audit trail, citation
gate, pause and resume, memo approvals, export). With an empty database it has nothing to
retrieve; load the corpus first (9.3) to see cited answers.

### 9.3 Full system

Needs the knowledge base (laws as JSONL and the 5,000 pilot judgment PDFs, kept outside the
repository), a model key, and a GPU for the embeddings. The steps are in `README.md`,
"Quick start": ingest the laws, ingest the judgments, embed both, then `naib serve`.
Ingestion and embedding of the pilot take about an hour on the student's machine.

## 10. If something looks wrong

| What you see | Why | What to do |
|---|---|---|
| The page does not load for a minute | The free host was asleep | Wait; reload once |
| "رمز الدخول غير صحيح." | Wrong access code | Check the code sent by the student |
| "انتهت ميزانية المهمة" on an answer | The agent reached its tool-call or token budget | Expected on broad questions; the answer is still gate-verified |
| A run ends with "فشلت المهمة" | The model provider refused the request (usually its rate limit) | Wait a minute and run it again |
| "الاعتماد والتصدير متاحان للمحامي فقط." | You are signed in with the student code | Sign out and use the lawyer code |
| An answer says the corpus has nothing | Either correct abstention, or the keyword search of the live site missed the source | Rephrase with the legal term; the full system retrieves more |
