# Natural Language to SQL

A FastAPI application that turns a question into a read-only SQL query, checks the query, executes it, and returns a natural-language answer. The UI is server-rendered with Jinja2 templates and can ask a follow-up question when the request is ambiguous.

Live app: <http://natural-language-to-sql-exc5.onrender.com/>

## Requirements

- Python 3.14 or newer
- [uv](https://docs.astral.sh/uv/)
- A Groq API key
- A PostgreSQL or MySQL database matching the schema in `src/database/db_reference.dbml`

## Setup

Install the locked dependencies:

```powershell
uv sync
```

Create a `.env` file in the project root:

```dotenv
GROQ_API_KEY=your-groq-api-key
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/database_name
# Optional; defaults to data/checkpoints.sqlite
CHECKPOINT_DB_PATH=data/checkpoints.sqlite
# Optional; defaults to a burst of 5 requests, refilling at 5 requests/minute
RATE_LIMIT_CAPACITY=5
RATE_LIMIT_REFILL_PER_MINUTE=5
```

Start the development server:

```powershell
uv run uvicorn --app-dir src main:app --reload
```

Open <http://127.0.0.1:8000>. The SQLite checkpointer stores paused conversations so a clarification can be answered after the app restarts. The checkpoint database is local workflow state; query execution still uses `DATABASE_URL`.

## Workflow

1. Schema understanding selects relevant tables and identifies the request intent.
2. An ambiguity classifier either routes to SQL generation or asks the user a follow-up question.
3. The user's answer resumes the same LangGraph thread and loops back through schema understanding.
4. SQL generation and automated review repeat until review passes or three attempts are exhausted.
5. The executor runs the approved read-only query and a response node summarizes its rows.

## HTTP endpoints

The browser UI uses server-rendered pages:

- `GET /` — initial question form
- `POST /query` — submit a question
- `POST /threads/{thread_id}/clarification` — submit the answer to a clarification question
- `GET /threads/{thread_id}` — render a thread's current status

JSON clients can use:

- `POST /api/queries` with `{"user_input": "Find the top customer"}`
- `POST /api/threads/{thread_id}/clarification` with `{"answer": "By total spending"}`
- `GET /api/threads/{thread_id}`
- `GET /health`

The query endpoint returns `status: "awaiting_clarification"` and a `thread_id` when LangGraph pauses. Send the answer to the clarification endpoint with that same thread ID. Completed requests return `final_response`, `sql_query`, and `query_results`.

After a completed or failed answer, the page offers **Ask another question** and opens a blank form. Submitting it creates a new LangGraph thread, so the new request starts with fresh state. The previous checkpoint remains available by its thread ID.

## Rate limiting

The app uses a thread-safe in-memory token bucket per client IP for new-query and clarification submissions. The default bucket allows a burst of 5 requests and refills at 5 requests per minute. Set `RATE_LIMIT_CAPACITY` and `RATE_LIMIT_REFILL_PER_MINUTE` to change those values. Rejected requests receive HTTP `429`, a `Retry-After` header, and a retry message in the HTML form. Health checks and read-only thread status requests do not consume tokens.

The limiter is process-local and resets when the service restarts. The Render setup runs one service instance because it uses a persistent disk for checkpoints; if the app later scales across instances, move token storage to a shared store such as Redis.

## Tests

Run unit, graph-flow, checkpoint-resume, API, and schema-parser tests:

```powershell
uv run python -m pytest -q
```

The tests mock model and SQL calls; they do not need a Groq key or a running database.

## Deploy to Render

This repository includes a Dockerfile and `render.yaml` Blueprint for a Render Web Service.

To build and run the same container locally:

```powershell
docker build -t nltosql .
docker run --rm -p 10000:10000 --env-file .env -v nltosql-data:/var/data nltosql
```

1. Push the repository to GitHub or another Render-connected Git provider.
2. In Render, create a new **Blueprint** and select this repository. Render reads `render.yaml` and builds the Docker image.
3. Set `GROQ_API_KEY` and `DATABASE_URL` when prompted. `DATABASE_URL` must point to a reachable PostgreSQL or MySQL database with the tables described in `src/database/db_reference.dbml`.
4. Deploy the service and wait for `/health` to pass. Render provides the public service URL.

The Blueprint mounts a 1 GB persistent disk at `/var/data` for LangGraph checkpoints. Render persistent disks require a paid Web Service and limit the service to one instance; the disk keeps paused clarification conversations available after restarts and deployments. See [Render Docker services](https://render.com/docs/docker), [Blueprint configuration](https://render.com/docs/blueprint-spec), and [persistent disks](https://render.com/docs/disks).
