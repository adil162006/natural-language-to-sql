"""FastAPI entry point with a durable LangGraph checkpointer."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from api.rate_limit import TokenBucketLimiter
from api.routes import router
from database.db import close_engine
from workflow.graph import build_graph


def _project_root() -> Path:
    """Find the templates and static directory in source and wheel installs."""
    candidates = (
        Path.cwd(),
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parent.parent,
    )
    return next(
        (
            candidate
            for candidate in candidates
            if (candidate / "templates" / "index.html").is_file()
        ),
        Path.cwd(),
    )


PROJECT_ROOT = _project_root()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Keep the SQLite checkpointer open for the lifetime of the web app."""
    # Initialize request-shared services as part of app startup.
    if getattr(app.state, "rate_limiter", None) is None:
        app.state.rate_limiter = TokenBucketLimiter.from_environment()
    checkpoint_path = (
        Path(
            os.getenv(
                "CHECKPOINT_DB_PATH", str(PROJECT_ROOT / "data" / "checkpoints.sqlite")
            )
        )
        .expanduser()
        .resolve()
    )
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    # Only allow the custom Pydantic types this graph stores in checkpoints.
    serializer = JsonPlusSerializer(
        allowed_msgpack_modules=[
            ("schemas.schema_understanding", "SchemaUnderstanding"),
            ("schemas.clarification", "Clarification"),
        ]
    )
    async with aiosqlite.connect(str(checkpoint_path)) as connection:
        checkpointer = AsyncSqliteSaver(connection, serde=serializer)
        await checkpointer.setup()
        app.state.graph = build_graph(checkpointer=checkpointer)
        try:
            yield
        finally:
            await close_engine()


app = FastAPI(
    title="Natural Language to SQL",
    description="Ask questions about the database in natural language.",
    version="0.1.0",
    lifespan=lifespan,
)
app.state.rate_limiter = TokenBucketLimiter.from_environment()
app.mount(
    "/static",
    StaticFiles(directory=str(PROJECT_ROOT / "static")),
    name="static",
)
app.include_router(router)


@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok"}
