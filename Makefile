# Convenience targets. On Windows without make, run the command on the right directly.

.PHONY: check test test-integration eval-small eval-full eval-report eval-injection schemas ui serve

check:            ## lint, format check, types
	ruff check . && ruff format --check . && mypy

test:             ## unit tests (no database, no network)
	pytest -m unit

test-integration: ## needs `docker compose up -d db`; builds and fills the naib_test database
	pytest -m integration

eval-small:       ## 10 items, 1 repetition, both modes (nightly)
	naib eval run --small && naib eval report

eval-full:        ## every golden item, 5 repetitions, both modes
	naib eval run && naib eval report

eval-report:      ## rebuild docs/eval-report.md from stored results, no LLM calls
	naib eval report

eval-injection:   ## the ten poisoned documents against the configured model (test database)
	naib eval injection

schemas:          ## regenerate prompts/tools.v1.json from the tool input models
	python scripts/generate_tool_schemas.py

ui:               ## build the web panel into ui/dist
	cd ui && npm ci && npm run build

serve:            ## API + web panel on http://127.0.0.1:8000
	naib serve
