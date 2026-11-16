"""Build the pieces a run needs from settings: provider, tool context, budget, harness."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from naib.agent.budget import Budget
from naib.agent.harness import EventSink, Harness
from naib.ingest.laws import AliasTable, load_alias_table
from naib.llm.adapter import LLMProvider
from naib.settings import Settings
from naib.store.models import LawArticle
from naib.tools.base import Embedder, ToolContext

ALIASES_PATH = Path(__file__).parents[3] / "data" / "law_aliases.yaml"


@lru_cache
def get_engine(db_url: str) -> Engine:
    return create_engine(db_url, pool_pre_ping=True)


def canonical_law_names(session: Session, kb_path: Path) -> list[str]:
    """Law names from the index file when present, otherwise from the database."""
    index = kb_path / "laws" / "laws_index.csv"
    names: list[str] = []
    if index.exists():
        with index.open(encoding="utf-8-sig") as handle:
            names = [row["law_name"] for row in csv.DictReader(handle)]
    stored = session.scalars(select(LawArticle.law_name).distinct()).all()
    return list(dict.fromkeys([*names, *stored]))


def build_aliases(session: Session, settings: Settings) -> AliasTable:
    return load_alias_table(ALIASES_PATH, canonical_law_names(session, settings.kb_path))


def build_provider(settings: Settings) -> LLMProvider:
    """Return the configured provider. An unknown name is a configuration error."""
    if settings.llm_provider == "fake":
        from naib.llm.providers.fake import FakeProvider

        if settings.fake_llm_script is not None:
            return FakeProvider.from_file(settings.fake_llm_script)
        return FakeProvider()
    if settings.llm_provider == "gemini":
        from naib.llm.providers.gemini import GeminiProvider

        key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else ""
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return GeminiProvider(
            key,
            settings.llm_model,
            settings.llm_temperature,
            settings.llm_min_interval_seconds,
            settings.gemini_use_vertex,
        )
    raise RuntimeError(f"unknown LLM_PROVIDER: {settings.llm_provider}")


@lru_cache
def get_embedder(device: str) -> Embedder | None:
    """Load the e5 query embedder once per process; ``none`` disables dense retrieval."""
    if device == "none":
        return None
    from naib.ingest.embed import SentenceTransformerEmbedder

    return SentenceTransformerEmbedder(device=device).embed_query


def build_harness(
    session: Session,
    settings: Settings,
    provider: LLMProvider | None = None,
    on_event: EventSink | None = None,
    embedder: Embedder | None = None,
) -> Harness:
    embed = embedder if embedder is not None else get_embedder(settings.embed_device)
    ctx = ToolContext(
        session=session,
        aliases=build_aliases(session, settings),
        embedder=embed,
        retrieval_mode="hybrid" if embed is not None else "lexical",
    )
    budget = Budget(
        settings.tool_call_budget, settings.token_budget, settings.wall_clock_budget_seconds
    )
    harness = Harness(
        session,
        provider or build_provider(settings),
        ctx,
        budget,
        ask_lawyer_timeout_hours=settings.ask_lawyer_timeout_hours,
    )
    if on_event is not None:
        harness.on_event = on_event
    return harness
