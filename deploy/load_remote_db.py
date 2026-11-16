"""Copy the corpus from the local database to a hosted PostgreSQL (for example Neon).

The hosted copy is for the keyword-search deployment (EMBED_DEVICE=none): embeddings are
NOT copied, which keeps the database near 200 MB and inside a free tier. Runs, traces and
approvals are not copied either; they hold questions and case facts.

Before running: create the schema on the target with
    DB_URL=<target> alembic upgrade head
Usage:
    python deploy/load_remote_db.py --target "postgresql://user:pass@host/db?sslmode=require"
The source is DB_URL from the environment / .env. Running it again replaces the corpus.
"""

from __future__ import annotations

import argparse

import psycopg

from naib.settings import get_settings

# Parents before children. Generated columns (tsv) and embeddings are left out by
# ``columns_of``.
TABLES = ("law_articles", "judgments", "judgment_texts", "judgment_sections", "citations_graph")


def plain(url: str) -> str:
    """psycopg wants ``postgresql://``; SQLAlchemy URLs say ``postgresql+psycopg://``."""
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def columns_of(connection: psycopg.Connection, table: str) -> tuple[str, ...]:
    rows = connection.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s AND is_generated = 'NEVER' "
        "AND column_name <> 'embedding' ORDER BY ordinal_position",
        (table,),
    ).fetchall()
    return tuple(row[0] for row in rows)


def copy_table(source: psycopg.Connection, target: psycopg.Connection, table: str) -> int:
    columns = columns_of(source, table)
    column_list = ", ".join(f'"{name}"' for name in columns)
    with (
        source.cursor().copy(f"COPY (SELECT {column_list} FROM {table}) TO STDOUT") as out,  # noqa: S608
        target.cursor().copy(f"COPY {table} ({column_list}) FROM STDIN") as into,
    ):
        for block in out:
            into.write(block)
    count = target.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608
    # Identity columns keep counting from the largest copied id.
    target.execute(
        f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "  # noqa: S608
        f"(SELECT coalesce(max(id), 1) FROM {table}))"
    )
    return int(count[0]) if count else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--target", required=True, help="connection URL of the hosted database")
    args = parser.parse_args()
    source_url = plain(get_settings().db_url)
    with psycopg.connect(source_url) as source, psycopg.connect(plain(args.target)) as target:
        names = ", ".join(reversed(TABLES))
        target.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
        for table in TABLES:
            print(f"{table}: {copy_table(source, target, table)} rows", flush=True)
        target.commit()
        size = target.execute("SELECT pg_size_pretty(pg_database_size(current_database()))")
        print("target database size:", size.fetchone()[0])  # type: ignore[index]


if __name__ == "__main__":
    main()
