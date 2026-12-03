import asyncio
import os
import re
from threading import Lock

from dotenv import load_dotenv
from sqlalchemy.engine import URL, Engine, create_engine, make_url
from sqlalchemy.sql import text

load_dotenv()

_engine: Engine | None = None
_engine_lock = Lock()


def _database_url() -> URL:
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not set. Add it to your environment or .env file."
        )

    url = make_url(raw_url)
    if url.get_backend_name() == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    elif url.get_backend_name() == "mysql":
        url = url.set(drivername="mysql+pymysql")
    return url


def get_engine() -> Engine:
    """Return the process-wide SQLAlchemy engine, creating it on demand."""
    global _engine
    with _engine_lock:
        if _engine is None:
            echo = os.getenv("SQLALCHEMY_ECHO", "false").lower() in {
                "1",
                "true",
                "yes",
            }
            _engine = create_engine(_database_url(), echo=echo, pool_pre_ping=True)
        return _engine


async def close_engine() -> None:
    """Dispose the process-wide engine during application shutdown."""
    global _engine
    with _engine_lock:
        engine, _engine = _engine, None
    if engine is not None:
        await asyncio.to_thread(engine.dispose)


_SQL_TOKENS = re.compile(
    r"--[^\n]*|/\*.*?\*/|'(?:''|\\.|[^'])*'|\"(?:\"\"|\\.|[^\"])*\"|"
    r"`(?:``|[^`])*`|\[[^\]]*\]|[A-Za-z_][A-Za-z0-9_$]*|;",
    re.DOTALL,
)
_WRITE_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "MERGE",
    "CREATE",
    "ALTER",
    "DROP",
    "TRUNCATE",
    "GRANT",
    "REVOKE",
    "CALL",
    "COPY",
    "DO",
    "INTO",
    "OUTFILE",
    "DUMPFILE",
}


def _validate_read_query(query: str) -> str:
    tokens = [
        match.group(0)
        for match in _SQL_TOKENS.finditer(query)
        if not match.group(0).startswith(("--", "/*", "'", '"', "`", "["))
    ]
    words = [token.upper() for token in tokens if token != ";"]
    if not words or words[0] not in {"SELECT", "WITH"}:
        raise ValueError(
            "Only SELECT queries (including read-only WITH queries) can be executed."
        )
    if any(word in _WRITE_KEYWORDS for word in words):
        raise ValueError(
            "The SQL contains a write or destructive operation and was rejected."
        )
    if tokens.count(";") > 1 or (";" in tokens and tokens[-1] != ";"):
        raise ValueError("Only one SQL statement can be executed at a time.")
    return query.strip().rstrip(";").strip()


async def execute_read_query(query: str) -> list[dict]:
    """Execute read-only SQL in a worker thread to support Windows event loops."""
    safe_query = _validate_read_query(query)
    return await asyncio.to_thread(_execute_read_query, safe_query)


def _execute_read_query(query: str) -> list[dict]:
    """Run the blocking driver call outside the FastAPI event loop."""
    with get_engine().connect() as connection:
        result = connection.execute(text(query))
        return [dict(row) for row in result.mappings().all()]
