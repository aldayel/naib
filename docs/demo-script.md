# Demo script

| Field | Value |
|---|---|
| Version | 1.0.0-rc1 |
| Date | 2026-11-16 |
| Length | About 12 minutes: 3 for UC-1, 4 for UC-2, 4 for UC-3, 1 for the trace and audit |
| Inputs | Real items from `evals/goldenset/commercial.yaml` (ids given with each input) |

This script says what the presenter types and clicks and what the system is built to do. With
the real model the wording of answers, the number of tool calls and even whether the agent
asks a question vary from run to run. Where the script says "expected", it means "what the
golden set expects and what the harness guarantees", not a recorded result. No evaluation result
is claimed here; see `docs/eval-report.md`.

## 0. Before the demo

| Step | Command or check |
|---|---|
| Database up | `docker compose up -d db`, then `curl http://127.0.0.1:8000/ready` returns `{"status":"ready",...}` once the server runs |
| Corpus loaded | Laws and pilot judgments ingested and embedded (README, steps 4 and 5) |
| UI built | `cd ui && npm ci && npm run build` |
| `.env` | `LLM_PROVIDER=gemini`, `LLM_MODEL` and `GEMINI_API_KEY` set; `EVALUATION_MODE=true` to show the agent or baseline toggle |
| Server | `naib serve`, open http://127.0.0.1:8000 |
| Model line | Under the run button the page shows "النموذج: ..." with the model and provider from `/config` |
| Dry run | Run scenario 1 once before the audience arrives; a free-tier key can be rate-limited |
| Fallback ready | A second terminal with the command of §4, not started |

Page layout (right to left): **المُدخل** (input), **سجل التنفيذ** (trace), **الإجابة** (answer).

## 1. Scenario UC-1: a research question, then a question the corpus cannot answer

### 1.1 Input (GS-021)

Select **سؤال بحثي**, paste, press **تشغيل**:

```text
ما أنواع الدعاوى التي تختص المحكمة التجارية بنظرها؟
```

### 1.2 What to show

| Moment | What appears | What to say |
|---|---|---|
| While running | Status "جارٍ التنفيذ…"; tool-call cards appear one by one in the trace pane, each with the tool, its arguments, the number of results and the time | The model chooses the tools; the harness runs only the seven allowed ones and logs each call before the next model turn |
| Gate | The card **تقرير بوابة الاستشهادات**: claims checked, passed, removed; citations checked and passed | This is a string check, not a model. A quote must be found verbatim in the full text of a source retrieved in this run |
| Answer | **الملخص**, then **الادعاءات الموثَّقة**: each claim with one or more citation chips | The golden set expects a citation to نظام المحاكم التجارية, المادة السادسة عشرة. That law was fetched from laws.boe.gov.sa (ADR-010) |
| Chip | Click a chip: a dialog opens with the full article and the quoted span highlighted. Press Escape: focus returns to the chip | The lawyer verifies the quote in one click |
| Removed claims | If any claim failed, **ادعاءات حُذفت لعدم ثبوت سندها** lists it with the reason | Nothing unverified is shown as an answer |
| Disclaimer | "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي" under the answer | It is a field of every answer, not a UI decoration |
| Footer of the trace | Tool calls used out of the budget of 12, total time | The budget is enforced by the harness |

### 1.3 A source that is missing from the corpus (GS-032)

Paste and run:

```text
ما الدعاوى التي أوجبت اللائحة التنفيذية لنظام المحاكم التجارية رفعها من محامٍ؟
```

The executive regulation of the Commercial Courts Law is not in the corpus (ADR-010). But some
commercial-court judgments quote it, for example "وهي من الدعاوى التي يجب أن يكون رفعها من محام
وفقا للمادة (الحادية والخمسين) من اللائحة التنفيذية لنظام المحاكم التجارية". So the run can end
in one of two ways, and both are correct:

| Outcome | What appears | What to say |
|---|---|---|
| Answer through judgments (more likely: seen in the live check of 2026-12-01) | Claims whose chips are **judgments**, not the regulation. The gate report often shows a removed claim under **ادعاءات حُذفت لعدم ثبوت سندها** with `quote_not_found_in_source` | The regulation itself is not in the corpus, so the agent found the rule where judgments quote it. Click a judgment chip to show the quoted sentence. Then point at the removed claim: it went beyond what any retrieved text says, so the gate removed it. This is the gate working, not a failure |
| Not found | The banner **لم يُعثر في المصادر** and a summary of what was searched | Without a source to quote, the system says so rather than guessing |

Either way, make the same point: a claim about the regulation survives only if a source
retrieved in this run contains its quote verbatim. Do not say the answer is legally complete;
the judgments quote parts of the regulation, not the whole of it.

### 1.4 Optional: the baseline on the same question

With `EVALUATION_MODE=true`, select **سير العمل الثابت** and run 1.1 again. The trace shows
exactly two tool calls (`search_law`, `search_judgments`) made by code, then one answer through
the same gate. Do not compare the two answers as evidence; that is what the evaluation is for.

## 2. Scenario UC-2: a case-intake brief with a question to the lawyer and a deadline

### 2.1 Input (GS-038, with the date clause removed so that a fact is missing)

Select **ملخص قضية**, paste, press **تشغيل**:

```text
صدر ضد موكلي حكم من الدائرة الابتدائية بالمحكمة التجارية بعدم اختصاصها نوعياً بنظر دعواه. ما آخر يوم لتقديم الاستئناف؟
```

The full golden item GS-038 is:

```text
صدر ضد موكلي حكم من الدائرة الابتدائية بالمحكمة التجارية بعدم اختصاصها نوعياً بنظر دعواه، وحُدد يوم 1448-05-10هـ موعداً لتسليم صورة نسخة الحكم. ما آخر يوم لتقديم الاستئناف؟
```

### 2.2 The pause

The system prompt tells the agent to call `ask_lawyer` when a fact that changes the answer is
missing, and a date is the first example it gives.

| Moment | What appears | What to say |
|---|---|---|
| Pause | Status "متوقفة بانتظار إجابة المحامي"; the card **سؤال من الوكيل للمحامي** with the question, optional choices and a free-text box | The run is stored in the database with its whole state and waits. There is no timeout |
| Answer | Type the missing fact and press **إرسال الإجابة** | The answer becomes the tool result and the same run continues under the same id |

Type as the answer:

```text
حُدد يوم 1448-05-10هـ موعداً لتسليم صورة نسخة الحكم.
```

If the model does not ask (it may answer conditionally instead), say so, and run the full
GS-038 text; the rest of the scenario is the same.

### 2.3 The brief

| Moment | What appears | What to say |
|---|---|---|
| Trace | A `compute_deadline` card; open it to show the arguments and the result with `steps` | The model is told never to do date arithmetic. The tool lists every step, including a move to the next working day |
| Deadlines | The table **المواعيد النظامية** with the Hijri and the Gregorian date | The harness keeps a deadline only if both dates equal a `compute_deadline` result of this run. A date the model made up is dropped |
| Expected value | The golden set expects 10 days from 1448-05-10: due 1448-05-21 هـ, 2026-11-01 م | This is the tool's output for those arguments, checked by the golden-set validator. Whether 10 days is the right period is a legal question for the lawyer; the brief cites the article it relied on |
| Claims by section | Facts labelled "من إفادة المحامي — دون استشهاد"; laws, precedents, issues and deadlines each with chips | Facts restate the lawyer's text and need no citation; every other claim does |
| Precedents | Judgment chips show case number, year and section; the dialog shows pseudonymized text (`شركة [أ]`, `شخص [ب]`) | Names are replaced at ingestion. The replacement is rule-based and not perfect (ADR-009) |
| Open questions | **أسئلة مفتوحة للمحامي** | Kept apart from sourced findings |

## 3. Scenario UC-3: a memo skeleton with approvals and export

### 3.1 The brief first (GS-036)

A memo starts from a completed brief. Select **ملخص قضية**, paste, press **تشغيل**, and wait for
"اكتملت المهمة":

```text
شركة مقاولات رفعت دعوى على موكلتي أمام المحكمة التجارية تطالبها بالمتبقي من قيمة عقد مقاولة، والعقد يتضمن بنداً بإحالة أي نزاع ينشأ عنه إلى التحكيم. موكلتي لم تقدم أي جواب بعد. ما الدفع المتاح لها وما المتوقع من المحكمة؟
```

### 3.2 The lawyer's position

Press **صياغة مذكرة من هذا الملخص**. The use case switches to **مسودة مذكرة** and a note says
which brief the memo is built on. Type the position (the presenter's own text, playing the
lawyer) and press **تشغيل**:

```text
موكلتي تتمسك بشرط التحكيم الوارد في العقد وتطلب عدم نظر الدعوى.
```

### 3.3 Section by section

| Step | Click | What appears | What to say |
|---|---|---|---|
| 1 | — | Status "بانتظار قرار المحامي على القسم المقترح"; the first section **أولاً: الوقائع** as a card with its claims and chips; the steps list shows 0 of 4 approved; **تصدير DOCX** is disabled | One section per step. Each section went through the same gate |
| 2 | **اعتماد** | The next section **ثانياً: الأسانيد النظامية** is drafted; new tool-call cards are added to the trace for it | Each section is a fresh agent run with its own tool budget; it must retrieve its sources again |
| 3 | **رفض**, type a note such as `اختصر واذكر نص المادة فقط`, then **تأكيد الرفض وإعادة الصياغة** | The same section is drafted again | A rejection is not silently kept: the note goes to the model and the section is redrafted |
| 4 | **اعتماد** on the redraft | Third section **ثالثاً: السوابق القضائية** | — |
| 5 | **تعديل**, change the text, **اعتماد النص المعدَّل** | Fourth section **رابعاً: الطلبات** | The lawyer's own text replaces the draft and is marked as edited in the export |
| 6 | Try the export before the last approval: in a second tab open `http://127.0.0.1:8000/api/runs/<run id>/export` | HTTP 409 "export is blocked until every section is approved" | The block is a server rule, not only a disabled button |
| 7 | **اعتماد** on the fourth section | "كل الأقسام معتمدة؛ المذكرة جاهزة للتصدير."; **تصدير DOCX** is enabled | — |
| 8 | **تصدير DOCX**, open the file | The memo with its four sections, the citations under each paragraph, and the disclaimer at the top and in the footer of every page | Nothing is sent or filed. The lawyer owns the file |

To get the run id for step 6, open the browser's developer tools before starting the memo and
read it from the address of the `/api/runs/<id>/events` request in the network tab.

## 4. Fallback: the same flow with no network and no key

If the network or the LLM fails, stop the server and start it with the scripted provider:

```bash
LLM_PROVIDER=fake EMBED_DEVICE=none EVALUATION_MODE=true naib serve
```

**What the fake provider does** (`src/naib/llm/providers/fake.py::default_policy`). It is a
fixed routine, not a model:

1. call `search_law` with the first 200 characters of the input as the query;
2. call `search_judgments` with the same query;
3. if the input contains the marker `[اسأل]`, call `ask_lawyer` with the fixed question
   "هل يوجد شرط تحكيم في العقد محل النزاع؟" and the choices نعم and لا;
4. call `finish`, quoting the first twelve words of each of the first two sources it retrieved.

**What stays real.** The tools, the database, the audit trail, the citation gate, the pause and
resume, the memo approvals, the export block and the DOCX. The quotes verify because they are
copied from retrieved text.

**What is not real.** The answers. Every claim has the same fixed sentence
("ورد في المصدر المسترجع النص الآتي.") and the summary says it is a test answer. The fake never
calls `compute_deadline`, so no deadline table appears, and its `ask_lawyer` question is always
the same whatever the facts. With `EMBED_DEVICE=none` retrieval is lexical only. Say this to the
audience in these words: the fallback shows the harness, not the model.

Fallback inputs:

| Scenario | Use case | Input | What happens |
|---|---|---|---|
| UC-1 | **سؤال بحثي** | The text of §1.1 | Two tool cards, the gate report, two claims with chips, the disclaimer |
| UC-2 with a pause | **ملخص قضية** | The text of §3.1 followed by ` [اسأل]` | Pause with the fixed arbitration question; press **نعم**; the run completes |
| UC-3 | **ملخص قضية**, then **صياغة مذكرة من هذا الملخص** | The text of §3.1 (no marker), then the position of §3.2 | Four sections; approve, reject or edit as in §3.3; export |

The marker `[اسأل]` only means something to the fake provider. Do not type it when the real
model is running.

A scripted run can also be prepared in advance: set `FAKE_LLM_SCRIPT` to a JSON file with a
list of steps (the format is in the docstring of `src/naib/llm/providers/fake.py`).

## 5. Screenshots

If nothing runs at all, show the screenshots in `docs/ui/`. They were written by the Playwright
tests (`ui/tests/naib.spec.ts`) against the fake provider, so the answers in them are the
mechanical ones described in §4.

| File | Shows | Use for |
|---|---|---|
| `docs/ui/01-input.png` | The page with a question typed | Layout, right-to-left |
| `docs/ui/02-live-trace.png` | Tool-call cards appearing during a run | The live trace |
| `docs/ui/03-answer-chips.png` | Claims with citation chips, the gate report, the disclaimer | UC-1 |
| `docs/ui/04-source-highlight.png` | The source dialog with the quote highlighted | Verifying a citation |
| `docs/ui/05-ask-lawyer.png` | The question card of a paused run | UC-2 pause |
| `docs/ui/06-memo-approval.png` | A proposed memo section; export disabled | UC-3 approval |
| `docs/ui/07-export-enabled.png` | All four sections approved; export enabled | UC-3 export |

No screen recording of a real-model run exists yet. Record scenarios 1 to 3 once the API key is
available, and keep the file outside git.

## 6. Questions the audience may ask during the demo

| Question | Short answer | Where |
|---|---|---|
| What if the model invents an article? | The claim fails the gate (no retrieved source holds the quote) and is listed as removed | `src/naib/agent/citation_gate.py::check_citation` |
| What if a judgment tells the model to ignore the rules? | The harness executes only allow-listed, schema-valid tool calls and gates the answer whatever the model wants | `tests/integration/test_injection.py::test_obedient_model_is_contained` |
| What if it runs forever? | 12 tool calls, a token budget, a wall-clock budget; then a labelled stop | `src/naib/agent/budget.py` |
| Is the cited quote enough to trust the claim? | No. The gate proves the quote exists in the source; the lawyer judges whether it supports the claim | `docs/adr/ADR-004-deterministic-citation-gate.md` |
| Are the names real? | Names are replaced by placeholders at ingestion by rules; some remain; the residue is measured | `docs/adr/ADR-009-reading-order-and-pseudonymization.md`, `docs/ingestion-report.md` |
