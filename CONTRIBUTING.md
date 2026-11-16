# Contributing

## Branches

`<type>/<short-slug>`, where type is one of `feat`, `fix`, `docs`, `chore`, `test`, `spike`.
Examples: `feat/p2-hijri`, `fix/ready-timeout`, `docs/adr-001-llm`.

One phase per branch. Never commit directly to `main`.

## Commits

`<type>(<scope>): <imperative summary>`, for example `feat(normalize): fold teh marbuta`.
Keep the subject under 72 characters. Explain *why* in the body when the change is not obvious.

## Before opening a pull request

Run from the repository root with the virtual environment active:

```text
ruff check .
ruff format --check .
mypy
pytest -m unit
```

These four are what CI runs (`.github/workflows/ci.yml`). All must pass, and the output goes in
the PR. The unit suite needs no database, no network, no GPU and no API key.

Also run, when your change touches what they cover:

```text
docker compose up -d db
pytest -m integration                 # tools, API flows, ingestion, injection suite
python -X utf8 scripts/generate_tool_schemas.py   # after changing a tool description or input model
cd ui && npm run build && npx playwright test     # after changing the UI or the run API
```

The integration suite drops and rebuilds its own `naib_test` database on every session and
never touches the development database. It needs the pilot PDFs in
`../knowledge-base/judgments_pilot` for the judgment tests; without them those tests skip, and
the skip must be mentioned in the PR, not hidden. Set `NAIB_KB_PATH=../knowledge-base` to
include the test of the real golden set. The Playwright tests rewrite the screenshots in
`docs/ui/`.

No test may call a real LLM. Tests use the scripted provider in
`src/naib/llm/providers/fake.py`.

### Local note for one developer machine

On the machine this project is developed on, globally installed Python packages register
plugins that break the tools. There, and only there, prefix the commands:

```text
PYDANTIC_DISABLE_PLUGINS=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -m unit
PYDANTIC_DISABLE_PLUGINS=1 naib serve
```

`PYDANTIC_DISABLE_PLUGINS=1` is for any command that imports the project;
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` is for pytest. This is not a project requirement: a clean
virtual environment and CI do not need either variable.

## Pull request template

Copy this into every PR description.

```markdown
## What changed

## Accountable owner
<one named team member who can explain every line>

## AI assistance used
<Tool and model, or "none". Link the AI_USE_DISCLOSURE.md row.>

## Evidence (tests/eval)
<The commands run and their real output. "Tests pass" without output is not evidence.>

## Risks
<What could be wrong, what is unverified, what a reviewer should check first.>
```

## Review rules

- One reviewer who is not the author approves. The reviewer reads the diff, not the summary.
- No legal content is invented: no article numbers, case numbers or quotes that are not in the
  knowledge base with a recorded source. Fixtures use real text; `tests/fixtures/SOURCE.md`
  records where each came from.
- No secrets, no real party names, no national IDs, no phone numbers, no IBANs, no emails in
  code, fixtures, logs or commits.
- A change that touches the harness rules (citation gate, budgets, allow-list, pseudonymization,
  free-text screening, disclaimer) needs the whole team, not one reviewer.
- A change to a prompt is a new prompt version or a recorded change in the prompt's header and
  in an ADR; `prompts/tools.v1.json` is generated, never edited by hand.
- A requirement that changes keeps its ID; update `docs/requirements.md` and the row in
  `docs/traceability.md` in the same PR.
- No document states an evaluation or ingestion number. Point to `docs/eval-report.md` or
  `docs/ingestion-report.md`.
