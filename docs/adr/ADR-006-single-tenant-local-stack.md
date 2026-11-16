# ADR-006: Single-tenant local stack

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The project runs for one semester with a small team. Judgment PDFs contain party names, and the
knowledge base sits on a personal disk. The course asks for a runnable system with a database,
retrieval and an audit trail, not a production service. Every extra service is something the
team must be able to explain and operate at the defense.

## Decision

- **Database.** One PostgreSQL 16 with pgvector, started by `docker compose up -d db`. It holds
  the laws, the judgments, the citation graph, the runs, the audit trail and the approvals.
  Alembic owns the schema (`migrations/versions/`).
- **One Python process.** `naib serve` runs FastAPI with the harness, the tools and retrieval
  in-process, and serves the built React page from `ui/dist`. The browser bundle calls only
  same-origin `/api` and `/config`; it holds no key and no backend address.
- **Runs.** A run executes inside the request, or in a background thread when the client passes
  `wait: false`. Live progress goes through an in-memory event bus and server-sent events
  (`src/naib/api/events.py`). The durable record is the `tool_calls` table.
- **Embeddings.** `intfloat/multilingual-e5-large` runs locally (`EMBED_DEVICE` = `cuda`, `cpu`
  or `none`). With `none` the tools use lexical retrieval only; tests and CI use this.
- **LLM.** Reached through the adapter (ADR-001); the only external service at run time.
- **Users.** One local user. No login, no roles, no tenants. The server binds to 127.0.0.1 by
  default.
- No Redis, Celery, Kubernetes or hosted vector store.

## Alternatives

- **A hosted vector database.** Managed index and scaling. Rejected: derived legal text and
  embeddings would leave the machine, with an account, a key and a cost; the corpus fits in
  PostgreSQL.
- **SQLite plus FAISS.** No Docker at all. Rejected: weaker full-text search, a second index
  format, and the lexical and dense filters could not share one SQL query.
- **A task queue (Redis and Celery) for runs.** Survives a server restart mid-run and scales
  workers. Rejected: one user and one run at a time do not need it; a thread and a table are
  enough. The price is that a run interrupted by a restart is not resumed automatically.
- **WebSockets for the live trace.** Two-way. Rejected: the stream is one-way; server-sent
  events are simpler and work over plain HTTP.
- **A separate web server for the UI.** Usual in production. Rejected: serving `ui/dist` from
  the same process removes CORS and configuration for a demo.

## Consequences

- One service to start, one volume to back up, one connection string.
- No horizontal scaling and no concurrency guarantees beyond a single user.
- The API has no authentication; it must not be exposed on a network.
- Live events are lost on restart; the stored trace is not.
- `docker-compose.yml` also defines an `api` service. Its image builds the web page, applies
  the migrations and serves API and UI, but it has no torch (lexical retrieval only) and no
  knowledge base. Hybrid retrieval and ingestion run from a checkout on the host with
  `naib serve` and the `naib` commands (`README.md`).
- The unit suite needs no database; the integration suite needs the compose database and
  builds its own `naib_test` database.

## References

- `docker-compose.yml`, `Dockerfile`, `src/naib/api/main.py`, `src/naib/api/events.py`
- `src/naib/agent/runtime.py`, `src/naib/settings.py`
- `docs/architecture.md` §3, §12
