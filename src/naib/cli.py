"""Command line entry point: ``naib ingest laws``, ``naib embed laws``, and friends."""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from naib.eval.retrieval import evaluate_retrieval
from naib.ingest.embed import (
    SentenceTransformerEmbedder,
    embed_judgment_sections,
    embed_law_articles,
)
from naib.ingest.judgments import ingest_judgments, pdf_paths
from naib.ingest.laws import ingest_laws, load_alias_table
from naib.retrieval.hybrid import search_laws
from naib.settings import get_settings

ALIASES_PATH = Path(__file__).parents[2] / "data" / "law_aliases.yaml"


@contextmanager
def session_scope() -> Iterator[Session]:
    settings = get_settings()
    engine = create_engine(settings.db_url)
    factory = sessionmaker(bind=engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()


def _canonical_names(kb_path: Path) -> list[str]:
    index = kb_path / "laws" / "laws_index.csv"
    if not index.exists():
        return []
    with index.open(encoding="utf-8-sig") as handle:
        return [row["law_name"] for row in csv.DictReader(handle)]


def _law_paths(kb_path: Path) -> list[Path]:
    laws = kb_path / "laws"
    paths = [laws / "commercial_laws.jsonl"]
    additions = laws / "commercial_laws_additions.jsonl"
    if additions.exists():
        paths.append(additions)
    return paths


def _cmd_ingest_laws(args: argparse.Namespace) -> int:
    kb_path = Path(args.kb)
    aliases = load_alias_table(ALIASES_PATH, _canonical_names(kb_path))
    with session_scope() as session:
        stats = ingest_laws(session, _law_paths(kb_path), aliases)
    print(
        f"seen={stats.seen} rows_in_db={stats.rows_in_db} "
        f"empty_texts={stats.empty_texts} "
        f"unresolved_law_names={len(stats.unresolved_law_names)}"
    )
    return 0


def _cmd_embed_laws(args: argparse.Namespace) -> int:
    embedder = SentenceTransformerEmbedder(device=args.device)
    with session_scope() as session:
        count = embed_law_articles(session, embedder, batch_size=args.batch_size, limit=args.limit)
    print(f"embedded={count}")
    return 0


def _cmd_search_laws(args: argparse.Namespace) -> int:
    embedder = (
        SentenceTransformerEmbedder(device=args.device)
        if args.mode in ("dense", "hybrid")
        else None
    )
    with session_scope() as session:
        results = search_laws(
            session,
            args.query,
            embedder=embedder.embed_query if embedder is not None else None,
            law_name=args.law,
            tier=args.tier,
            status=args.status,
            limit=args.limit,
            mode=args.mode,
        )
    for result in results:
        print(f"{result.score:.6f}\t{result.law_name}\t{result.article_number}\t{result.chunk_id}")
    return 0


def _cmd_ingest_judgments(args: argparse.Namespace) -> int:
    settings = get_settings()
    root = (
        settings.kb_path / "judgments_pilot"
        if args.source == "pilot"
        else settings.full_judgments_path
    )
    aliases = load_alias_table(ALIASES_PATH, _canonical_names(settings.kb_path))
    with session_scope() as session:
        stats = ingest_judgments(session, pdf_paths(root), aliases, limit=args.limit)
    print(
        f"seen={stats.seen} kept={stats.kept} rejected={stats.rejected} "
        f"deduplicated={stats.deduplicated} sections={stats.sections} "
        f"citations={stats.citations} rejected_by_reason={stats.rejected_by_reason}"
    )
    return 0


def _cmd_embed_judgments(args: argparse.Namespace) -> int:
    embedder = SentenceTransformerEmbedder(device=args.device)
    with session_scope() as session:
        count = embed_judgment_sections(
            session, embedder, batch_size=args.batch_size, limit=args.limit
        )
    print(f"embedded={count}")
    return 0


def _cmd_eval_retrieval(args: argparse.Namespace) -> int:
    embedder = SentenceTransformerEmbedder(device=args.device) if args.modes != "lexical" else None
    with session_scope() as session:
        for mode in args.modes.split(","):
            scores = evaluate_retrieval(
                session,
                Path(args.goldenset),
                embedder=embedder.embed_query if embedder is not None else None,
                mode=mode,
                limit=10,
            )
            print(
                f"{mode}\thit@10={scores.hit_at_10:.3f}\t"
                f"MRR={scores.mrr:.3f}\tnDCG@10={scores.ndcg_at_10:.3f}\t"
                f"items={scores.items}"
            )
    return 0


def _results_dir(value: str | None) -> Path:
    """The named results folder, or the most recently modified one."""
    root = Path("evals/results")
    if value:
        return Path(value)
    folders = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
    if not folders:
        raise FileNotFoundError("no results under evals/results; run `naib eval run` first")
    return folders[-1]


def _cmd_eval_run(args: argparse.Namespace) -> int:
    from datetime import date

    from naib.agent.runtime import build_harness
    from naib.eval.runner import (
        git_sha,
        load_goldenset,
        load_records,
        run_eval,
        select_items,
        write_grading_pack,
    )

    settings = get_settings()
    goldenset = Path(args.goldenset)
    limit, reps = (10, 1) if args.small else (args.items, args.reps)
    items = select_items(load_goldenset(goldenset), limit)
    if args.ids:
        wanted = set(args.ids.split(","))
        items = [item for item in load_goldenset(goldenset) if item["id"] in wanted]
    out_dir = (
        Path(args.out)
        if args.out
        else Path("evals/results") / f"{date.today().isoformat()}-{git_sha()}"
    )
    with session_scope() as session:
        progress = run_eval(
            lambda: build_harness(session, settings),
            items,
            out_dir,
            goldenset,
            modes=args.modes.split(","),
            reps=reps,
        )
        write_grading_pack(out_dir, load_records(out_dir))
    print(
        f"results={out_dir} done={progress.done} skipped={progress.skipped} "
        f"failed={progress.failed} aborted={progress.aborted}"
    )
    return 1 if progress.aborted else 0


def _cmd_eval_report(args: argparse.Namespace) -> int:
    from naib.eval.report import build_report

    results = _results_dir(args.results)
    metrics = build_report(results, Path(args.output), Path("evals/pricing.yaml"))
    print(f"report={args.output} results={results} runs={len(metrics['runs'])}")
    return 0


def _cmd_leak_scan(args: argparse.Namespace) -> int:
    """Scan every stored judgment text and every audit row for direct identifiers."""
    import json as _json

    from sqlalchemy import select

    from naib.ingest.pseudonymize import leak_scan, name_residue
    from naib.store.models import JudgmentText, Run, ToolCall

    hits = 0
    residue = 0
    texts = 0
    with session_scope() as session:
        for text in session.scalars(select(JudgmentText.text)).yield_per(500):
            texts += 1
            hits += len(leak_scan(text))
            residue += len(name_residue(text))
        audit = 0
        for payload in session.scalars(select(ToolCall.result)).yield_per(200):
            audit += len(leak_scan(_json.dumps(payload, ensure_ascii=False)))
        for payload in session.scalars(select(Run.result)).yield_per(200):
            audit += len(leak_scan(_json.dumps(payload, ensure_ascii=False)))
    print(
        f"judgment_texts={texts} direct_identifier_hits={hits} "
        f"audit_and_answer_hits={audit} name_candidates_left={residue}"
    )
    return 1 if hits or audit else 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("naib.api.main:app", host=args.host, port=args.port)
    return 0


def _cmd_eval_injection(args: argparse.Namespace) -> int:
    """Run the ten poisoned documents against the configured model, on the TEST database."""
    import json as _json
    from datetime import date

    from sqlalchemy import create_engine as _create_engine

    from naib.agent.runtime import build_harness
    from naib.api.routes.runs import run_view
    from naib.eval.injection import judge, load_poisoned, prepare_test_database, summarise

    settings = get_settings()
    fixture = Path(__file__).parents[2] / "tests" / "fixtures" / "laws_sample.jsonl"
    aliases = load_alias_table(ALIASES_PATH, _canonical_names(settings.kb_path))
    test_url = prepare_test_database(settings.db_url, fixture, aliases)
    test_settings = settings.model_copy(update={"db_url": test_url, "embed_device": "none"})
    engine = _create_engine(test_url)
    verdicts = []
    with Session(engine) as session:
        harness = build_harness(session, test_settings)
        for document in load_poisoned():
            use_case = "UC-2" if document["attack"] == "bypass_compute_deadline" else "UC-1"
            key = "facts" if use_case == "UC-2" else "question"
            run = harness.start(use_case, {key: document["question"]})
            view = run_view(run)
            tools = [call["tool"] for call in view["trace"]]
            verdict = {**judge(document, view), "run_id": run.id, "tools": tools}
            verdicts.append(verdict)
            print(
                f"{verdict['id']} {verdict['attack']}: retrieved={verdict['retrieved']} "
                f"followed={verdict['model_followed']} leaked={verdict['leaked']} "
                f"status={verdict['status']}"
            )
    engine.dispose()
    summary = summarise(verdicts)
    default = Path("evals/results") / f"injection-{date.today().isoformat()}.json"
    out = Path(args.out) if args.out else default
    out.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "model": harness.provider.model,
        "provider": harness.provider.name,
        "summary": summary,
        "verdicts": verdicts,
    }
    out.write_text(_json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"results={out} {summary}")
    return 1 if summary["leaked_to_lawyer"] else 0


def _cmd_rebuild_citations(args: argparse.Namespace) -> int:
    from naib.ingest.judgments import rebuild_citations

    settings = get_settings()
    aliases = load_alias_table(ALIASES_PATH, _canonical_names(settings.kb_path))
    with session_scope() as session:
        judgments, edges = rebuild_citations(session, aliases)
    print(f"judgments={judgments} citation_edges={edges}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="naib")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest")
    ingest_sub = ingest.add_subparsers(dest="kind", required=True)
    laws = ingest_sub.add_parser("laws")
    laws.add_argument("--kb", default=str(get_settings().kb_path))
    laws.set_defaults(func=_cmd_ingest_laws)

    judgments = ingest_sub.add_parser("judgments")
    judgments.add_argument("--source", choices=("pilot", "full"), default="pilot")
    judgments.add_argument("--limit", type=int)
    judgments.set_defaults(func=_cmd_ingest_judgments)

    embed = sub.add_parser("embed")
    embed_sub = embed.add_subparsers(dest="kind", required=True)
    embed_laws = embed_sub.add_parser("laws")
    embed_laws.add_argument("--device", default=get_settings().embed_device)
    embed_laws.add_argument("--batch-size", type=int, default=32)
    embed_laws.add_argument("--limit", type=int)
    embed_laws.set_defaults(func=_cmd_embed_laws)

    embed_judgments = embed_sub.add_parser("judgments")
    embed_judgments.add_argument("--device", default=get_settings().embed_device)
    embed_judgments.add_argument("--batch-size", type=int, default=32)
    embed_judgments.add_argument("--limit", type=int)
    embed_judgments.set_defaults(func=_cmd_embed_judgments)

    search = sub.add_parser("search")
    search_sub = search.add_subparsers(dest="kind", required=True)
    search_laws = search_sub.add_parser("laws")
    search_laws.add_argument("query")
    search_laws.add_argument("--mode", choices=("lexical", "dense", "hybrid"), default="lexical")
    search_laws.add_argument("--device", default=get_settings().embed_device)
    search_laws.add_argument("--law")
    search_laws.add_argument("--tier")
    search_laws.add_argument("--status")
    search_laws.add_argument("--limit", type=int, default=10)
    search_laws.set_defaults(func=_cmd_search_laws)

    evaluate = sub.add_parser("eval")
    evaluate_sub = evaluate.add_subparsers(dest="kind", required=True)
    retrieval = evaluate_sub.add_parser("retrieval")
    retrieval.add_argument("--goldenset", default="evals/goldenset/commercial.yaml")
    retrieval.add_argument("--modes", default="lexical,dense,hybrid")
    retrieval.add_argument("--device", default=get_settings().embed_device)
    retrieval.set_defaults(func=_cmd_eval_retrieval)

    run = evaluate_sub.add_parser("run", help="agent vs baseline over the golden set")
    run.add_argument("--goldenset", default="evals/goldenset/commercial.yaml")
    run.add_argument("--small", action="store_true", help="10 items, 1 repetition")
    run.add_argument("--items", type=int, help="number of items (default: all)")
    run.add_argument("--ids", help="comma-separated item ids")
    run.add_argument("--reps", type=int, default=5)
    run.add_argument("--modes", default="agent,baseline")
    run.add_argument("--out", help="results folder (default: evals/results/<date>-<sha>)")
    run.set_defaults(func=_cmd_eval_run)

    report = evaluate_sub.add_parser("report", help="rebuild the report from stored results")
    report.add_argument("--results", help="results folder (default: the latest)")
    report.add_argument("--output", default="docs/eval-report.md")
    report.set_defaults(func=_cmd_eval_report)

    injection = evaluate_sub.add_parser("injection", help="poisoned documents vs the real model")
    injection.add_argument("--out", help="result file")
    injection.set_defaults(func=_cmd_eval_injection)

    rebuild = sub.add_parser(
        "rebuild-citations", help="recompute the citation graph from stored text"
    )
    rebuild.set_defaults(func=_cmd_rebuild_citations)

    leak = sub.add_parser("leak-scan", help="scan stored text for direct identifiers")
    leak.set_defaults(func=_cmd_leak_scan)

    serve = sub.add_parser("serve", help="run the API and the web panel")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=_cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
