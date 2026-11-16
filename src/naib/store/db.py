"""Database connectivity helpers."""

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError


def database_reachable(db_url: str, timeout_seconds: int = 5) -> bool:
    """Return True when a connection can run ``SELECT 1`` against ``db_url``.

    ``timeout_seconds`` bounds the attempt, so a readiness probe can never hang the API.
    """
    connect_args: dict[str, object] = {}
    if db_url.startswith("postgresql"):
        connect_args["connect_timeout"] = timeout_seconds
    engine = create_engine(db_url, connect_args=connect_args)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    else:
        return True
    finally:
        engine.dispose()
