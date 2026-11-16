# Naib web UI

One Arabic, right-to-left page with three panes: input, live trace, answer.
React + Vite + TypeScript, plain CSS, no state library. The bundle only calls the
same-origin `/api` and `/config`; it holds no key and no backend address.

## Run

All `npm` commands run inside `ui/`. The backend command runs from the repo root (Git Bash):

    PYDANTIC_DISABLE_PLUGINS=1 EMBED_DEVICE=none LLM_PROVIDER=fake EVALUATION_MODE=true .venv/Scripts/python -m uvicorn naib.api.main:app --port 8765

- Development: start the backend, then `npm run dev` and open http://localhost:5173
  (Vite proxies `/api` and `/config` to port 8765).
- Production: `npm run build`, then start the backend and open http://localhost:8765/.
  The backend serves `ui/dist` only if the folder exists when it starts, so restart it
  after the first build.
- Tests: `npm run build`, then `npx playwright test` (first time: `npx playwright install chromium`).
  Playwright starts the backend itself with the scripted `fake` model, or reuses one
  already on port 8765. The tests rewrite the screenshots below.

## File map (`ui/`)

| File | Purpose |
|---|---|
| `src/App.tsx` | Page state and the single flow: POST, follow live events, reload the run |
| `src/api.ts` | Every HTTP call and the Server-Sent Events subscription |
| `src/types.ts` | TypeScript shapes of the backend JSON |
| `src/labels.ts` | Arabic wording for backend codes (tools, outcomes, labels, reasons) |
| `src/run.ts` | Pure helpers: current answer, quote position, error wording |
| `src/components/InputPane.tsx` | Use case, mode toggle (evaluation mode only), text, run button |
| `src/components/TracePane.tsx` | Tool-call cards, gate report, removed (unsupported) claims |
| `src/components/AnswerPane.tsx` | Chooses question card, answer or memo |
| `src/components/AnswerView.tsx` | Summary, claims with chips, deadlines, open questions, disclaimer |
| `src/components/CitationChip.tsx` | Citation chip and the one-line source title |
| `src/components/SourceModal.tsx` | Source viewer (`<dialog>`) with the quote highlighted |
| `src/components/QuestionCard.tsx` | `ask_lawyer` question with choices and free text |
| `src/components/MemoView.tsx` | Memo progress, approval card, DOCX export |
| `src/styles.css` | All styling |
| `tests/naib.spec.ts`, `playwright.config.ts` | End-to-end tests and their configuration |

## Screenshots (written by the tests)

`01-input.png`, `02-live-trace.png`, `03-answer-chips.png`, `04-source-highlight.png`,
`05-ask-lawyer.png`, `06-memo-approval.png`, `07-export-enabled.png`
