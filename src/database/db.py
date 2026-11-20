import os
import re

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.sql import text

load_dotenv()

_engine: AsyncEngine | None = None


def _database_url() -> URL:
    raw_url = os.getenv("DATABASE_URL")
    if not raw_url:
        raise RuntimeError("DATABASE_URL is not set. Add it to your environment or .env file.")

    url = make_url(raw_url)
    if url.drivername == "postgres":
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername == "mysql":
        url = url.set(drivername="mysql+aiomysql")
    return url


def get_engine() -> AsyncEngine:
    """Return the process-wide async SQLAlchemy engine, creating it on demand."""
    global _engine
    if _engine is None:
        echo = os.getenv("SQLALCHEMY_ECHO", "false").lower() in {"1", "true", "yes"}
        _engine = create_async_engine(_database_url(), echo=echo, pool_pre_ping=True)
    return _engine


async def close_engine() -> None:
    """Dispose the process-wide engine during application shutdown."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


_SQL_TOKENS = re.compile(
    r"--[^\n]*|/\*.*?\*/|'(?:''|\\.|[^'])*'|\"(?:\"\"|\\.|[^\"])*\"|"
    r"`(?:``|[^`])*`|\[[^\]]*\]|[A-Za-z_][A-Za-z0-9_$]*|;",
    re.DOTALL,
)
_WRITE_KEYWORDS = {
    "INSERT", "UPDATE", "DELETE", "MERGE", "CREATE", "ALTER", "DROP",
    "TRUNCATE", "GRANT", "REVOKE", "CALL", "COPY", "DO", "INTO",
    "OUTFILE", "DUMPFILE",
}


def _validate_read_query(query: str) -> str:
    tokens = [
        match.group(0)
        for match in _SQL_TOKENS.finditer(query)
        if not match.group(0).startswith(("--", "/*", "'", '"', "`", "["))
    ]
    words = [token.upper() for token in tokens if token != ";"]
    if not words or words[0] not in {"SELECT", "WITH"}:
        raise ValueError("Only SELECT queries (including read-only WITH queries) can be executed.")
    if any(word in _WRITE_KEYWORDS for word in words):
        raise ValueError("The SQL contains a write or destructive operation and was rejected.")
    if tokens.count(";") > 1 or (";" in tokens and tokens[-1] != ";"):
        raise ValueError("Only one SQL statement can be executed at a time.")
    return query.strip().rstrip(";").strip()


async def execute_read_query(query: str) -> list[dict]:
    """Execute one read-only SQL statement and return rows as dictionaries."""
    safe_query = _validate_read_query(query)
    async with get_engine().connect() as connection:
        result = await connection.execute(text(safe_query))
        return [dict(row) for row in result.mappings().all()]
