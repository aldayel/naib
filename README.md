# Naib (نائب)

Arabic-first legal research assistant for Saudi **commercial** law. One tool-using LLM agent
inside a harness that enforces budgets, verifies every citation with a deterministic string
check, and leaves every decision to a lawyer.

Course: SWE 485 (Advanced Software Engineering with AI), King Saud University.

## Status (1.0.0-rc1, 2026-11-16)

Built: ingestion, hybrid retrieval, seven tools, the agent harness with the citation gate, the
fixed-workflow baseline, the evaluation runner, the API and the Arabic web page. A first
evaluation with the real model was run (44 items, one repetition). Not done yet: human grading
and legal review of the golden set. `CHANGELOG.md` lists what exists and the known limitations.
The reviewer guide is `docs/user-guide.md`. Start with `docs/final-report.md`; full tables are in `docs/eval-report.md`, ingestion numbers
in `docs/ingestion-report.md`, the security review in `docs/security-review.md`.

Three use cases: UC-1 research question, UC-2 case-intake brief, UC-3 memo skeleton approved
section by section. Seven tools: `search_law`, `get_article`, `search_judgments`,
`get_judgment`, `judgments_citing`, `compute_deadline`, `ask_lawyer`.

## Prerequisites

- Python 3.11 or 3.12, Docker (for PostgreSQL 16 + pgvector), Node.js with npm (for the UI).
- The knowledge base in `../knowledge-base` (law JSONL files and the pilot judgment PDFs). It is
  built with `knowledge-base/tools/build_kb.py` and is **not in git**. Without it you can still
  run the unit tests and the offline demo on an empty database, but searches return nothing.
- For embeddings: a CUDA GPU is recommended (`EMBED_DEVICE=cuda`); `cpu` works but is slow;
  `none` skips embeddings and uses lexical retrieval only.
- For real answers: a Gemini API key (a free-tier key works). The LLM provider is proposed,
  pending instructor approval (`docs/adr/ADR-001-llm-provider-adapter.md`).

## Quick start

Commands are for Git Bash from the repository root. In PowerShell, activate the environment
with `.venv\Scripts\Activate.ps1` and use `copy` instead of `cp`.

```bash
# 1. Database
docker compose up -d db

# 2. Python environment
python -m venv .venv
source .venv/Scripts/activate          # Linux or macOS: source .venv/bin/activate
pip install -e ".[dev]"
pip install -e ".[embeddings]"         # torch + sentence-transformers; skip if EMBED_DEVICE=none
cp .env.example .env                   # then set GEMINI_API_KEY and LLM_MODEL in .env
                                       # (a key that starts with "AQ." is a Vertex AI express key:
                                       #  also set GEMINI_USE_VERTEX=true)

# 3. Schema
alembic upgrade head

# 4. Laws: load both JSONL files, then embed
naib ingest laws
naib embed laws

# 5. Judgments: the 5,000-PDF pilot, then embed (long; both steps can be re-run safely)
naib ingest judgments --source pilot
naib embed judgments

# 6. Web page
cd ui && npm ci && npm run build && cd ..

# 7. Run: API and web page on http://127.0.0.1:8000
naib serve
```

`GET /health` answers as soon as the process is up; `GET /ready` returns 503 until the
database answers. The server serves `ui/dist` only if it existed at start-up, so restart
`naib serve` after the first UI build. Install a torch build that matches your GPU before step 2
if the default wheel does not.

### Docker

`docker compose up -d --build` starts the database and an `api` container that applies the
migrations and serves the API and the built web page on http://127.0.0.1:8000. The image has no
torch, so it runs with `EMBED_DEVICE=none` (lexical retrieval only), and it does not contain the
knowledge base: run the ingestion steps 4 and 5 from the host against the same database. For
hybrid retrieval use `naib serve` on the host as above.

### Access control

By default the API is open: fine on your own machine, not on a network. Before deploying, set
at least one of these in `.env` (long random values):

```
LAWYER_ACCESS_CODE=...     # everything
STUDENT_ACCESS_CODE=...    # UC-1 and UC-2 only
```

When at least one is set, every `/api/*` call needs the header `Authorization: Bearer <code>`,
otherwise the answer is 401. The web page asks for the code once, keeps it in the browser tab
(`sessionStorage`) and has a «خروج» (logout) button. `GET /api/session` returns the role of a
code. `/health`, `/ready`, `/config` and the static web page stay open; `/config` reports
`auth_required`.

| | lawyer | student |
|---|---|---|
| Start UC-1 / UC-2, read runs, sources and events, answer an `ask_lawyer` question | yes | yes |
| Start UC-3 (memo), `POST /approval`, `GET /export` | yes | 403 |

The live-trace route `GET /api/runs/{id}/events` also accepts the code as `?access=<code>`,
because the browser's EventSource cannot send headers. That puts the code in the URL of that
one request, so serve the app over HTTPS and keep access logs private.

Limits: these are two shared codes, not user accounts. The API knows a caller's role, not who
they are, so anyone with a valid code can read or answer any run whose id they know, and the
audit trail does not record who acted. There is no rate limiting or lock-out after wrong
codes, and a code is changed only by editing `.env` and restarting. Code: `src/naib/api/auth.py`.

## Deployment

Two routes exist. Both need `LAWYER_ACCESS_CODE` (see "Access control"); a public
deployment sets `REQUIRE_ACCESS_CODE=true` so the API refuses to start without it.

### Free: Render web service + Neon database (keyword search only)

Live since 2026-11-16 at <https://naib.onrender.com> (access code required; keyword search
only; the first request after a quiet period takes about a minute).

No free host can hold the full system (about 870 MB of database with embeddings, plus a
2 GB embedding model), so the free deployment runs without the embedding model
(`EMBED_DEVICE=none`). Search is then lexical only: on the golden set it finds the expected
article in the top ten for 63% of items, against 80% for hybrid search (see
`docs/ingestion-report.md`). Everything else is the same code.

```text
# 1. Create a free Neon project; copy its connection string.
# 2. Create the schema and copy the corpus (no embeddings, no runs): about 220 MB.
DB_URL="postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require" alembic upgrade head
python deploy/load_remote_db.py --target "postgresql://USER:PASSWORD@HOST/DB?sslmode=require"
# 3. On Render: New > Blueprint > this repository. render.yaml describes the service;
#    Render asks for DB_URL, GEMINI_API_KEY, LAWYER_ACCESS_CODE, STUDENT_ACCESS_CODE.
```

Limits: the service sleeps after 15 minutes without visits and takes about a minute to
wake; the free Neon database also pauses when idle; everyone with a code shares one model
key and its quota; questions and case facts are sent to the model provider, so do not
enter real client data.

### Full quality in one container (needs a paid or self-managed host)

`deploy/Dockerfile` builds one image with PostgreSQL 16 + pgvector (corpus restored at
build time), the e5 model on CPU, the API and the panel. It needs about 2 GB of RAM.
`deploy/deploy_space.py` sends it to a Hugging Face Space; Docker Spaces need a PRO
subscription there (checked on 2026-11-16), so this route is not free.

```text
docker build -f deploy/Dockerfile -t naib-space .
docker run -p 7860:7860 -e GEMINI_API_KEY=... -e LAWYER_ACCESS_CODE=... naib-space
```

Runs and traces live inside that container and are lost when it restarts.

## Offline demo (no API key, no GPU)

```bash
LLM_PROVIDER=fake EMBED_DEVICE=none EVALUATION_MODE=true naib serve
```

The `fake` provider is a fixed script, not a model: it searches the laws, searches the
judgments, asks the lawyer one question if the input contains `[اسأل]`, then finishes by
quoting the first sources it retrieved. Its answers are mechanical and say nothing about answer
quality, but the whole path is real: tools, audit trail, citation gate, pause and resume, memo
approvals, export. `docs/demo-script.md` has the three demo scenarios and this fallback.

## Tests and checks

```bash
ruff check . && ruff format --check . && mypy
pytest -m unit                         # no database, no network, no key
pytest -m integration                  # needs: docker compose up -d db (builds its own naib_test database)
python -X utf8 scripts/validate_goldenset.py --kb ../knowledge-base   # needs the database and the knowledge base
python -X utf8 scripts/validate_extraction.py --kb ../knowledge-base
cd ui && npx playwright test           # UI tests against the fake provider; first time: npx playwright install chromium
```

Set `NAIB_KB_PATH=../knowledge-base` to also run the test of the real golden set.

## Evaluation

```bash
naib eval retrieval                    # hit@10, MRR, nDCG per retrieval mode; no LLM
naib eval run --small                  # 10 items, 1 repetition, agent and baseline
naib eval run                          # all items, 5 repetitions; resumable
naib eval report                       # writes docs/eval-report.md from the stored records
naib eval injection                    # ten poisoned documents, on a separate test database
naib leak-scan                         # direct identifiers in stored texts, audit rows and answers
```

`naib eval run` and `naib eval injection` call the configured LLM. On a free-tier key set
`LLM_MIN_INTERVAL_SECONDS` in `.env` (for example 7) to stay under the rate limit. Results go to
`evals/results/` (not in git).

## Layout

```text
src/naib/text/        normalize.py (the one Arabic normalization function), hijri.py
src/naib/ingest/      laws, boe (fetch from laws.boe.gov.sa), layout (reading order), judgments,
                      pseudonymize, sections, citations, embed
src/naib/store/       SQLAlchemy models (Alembic versions are in migrations/)
src/naib/retrieval/   hybrid.py: lexical + dense, reciprocal rank fusion
src/naib/tools/       the seven tools, registry.py (allow-list), base.py
src/naib/agent/       harness, citation_gate, schemas, budget, audit, prompts, runtime
src/naib/llm/         adapter.py; providers/gemini.py, providers/fake.py
src/naib/baseline/    workflow.py: fixed retrieve-then-answer
src/naib/eval/        goldenset, runner, metrics, report, injection, retrieval
src/naib/api/, cli.py FastAPI app, run routes, DOCX export, live events; the `naib` command
prompts/              versioned prompts and the generated tools.v1.json
evals/                golden set, injection suite, extraction truth set, pricing
ui/                   React + Vite + TypeScript, Arabic, right-to-left (see docs/ui/README.md)
tests/                unit/, integration/, fixtures/ (small real excerpts, see SOURCE.md)
docs/                 charter, requirements, traceability, architecture, adr/, demo-script, defense-notes
```

## Rules that shape the code

- No claim without a citation; every quote is checked verbatim against a source of the same run.
- Retrieved text is data, never instructions.
- Party names are pseudonymized at ingestion; direct identifiers are never stored.
- At most 12 tool calls, a token budget and a wall-clock budget per task, enforced by the harness.
- Nothing is sent or filed; every answer and export carries "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي".

## Data

The knowledge base lives outside this repository at `../knowledge-base` (`KB_PATH` in `.env`);
read its `README.md` for the known data defects. Do not edit it, and never commit judgments,
manifests, PDFs or evaluation results. Two laws were added from laws.boe.gov.sa
(`docs/adr/ADR-010-boe-fetch-and-tls.md`); the executive regulation of the Commercial Courts
Law is not in the corpus.
