"""HTML and JSON routes backed by the same LangGraph service functions."""

from pathlib import Path
import json

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from api.models import ClarificationRequest, QueryRequest, WorkflowResponse
from api.rate_limit import RateLimitDecision, TokenBucketLimiter
from api.services import get_thread_status, resume_clarification, start_query, stream_clarification, stream_query
from database.schema_parser import load_schema_catalog

PROJECT_ROOT = next(
    (
        candidate
        for candidate in (
            Path.cwd(),
            Path(__file__).resolve().parents[2],
            Path(__file__).resolve().parents[1],
        )
        if (candidate / "templates" / "index.html").is_file()
    ),
    Path.cwd(),
)
templates = Jinja2Templates(directory=str(PROJECT_ROOT / "templates"))
router = APIRouter()
SCHEMA_CATALOG = load_schema_catalog()


def _event_stream(events):
    async def encoded():
        async for event in events:
            yield f"data: {json.dumps(event)}\n\n"
    return StreamingResponse(encoded(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _page(
    request: Request,
    result: WorkflowResponse | None,
    status_code: int = 200,
    error: str | None = None,
    headers: dict[str, str] | None = None,
):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"result": result, "error": error},
        status_code=status_code,
        headers=headers,
    )


def _check_rate_limit(request: Request) -> RateLimitDecision:
    """Charge a token for an LLM-triggering submission using the client IP."""
    client_key = request.client.host if request.client else "unknown"
    # Lifespan normally creates this once per app process. The lazy fallback
    # also supports ASGI mounts and test/development setups with custom lifespans.
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        limiter = TokenBucketLimiter.from_environment()
        request.app.state.rate_limiter = limiter
    return limiter.consume(client_key)


def _rate_limited_response(
    request: Request,
    decision: RateLimitDecision,
    result: WorkflowResponse | None = None,
):
    message = (
        f"Too many requests. Please wait {decision.retry_after} seconds and try again."
    )
    headers = {"Retry-After": str(decision.retry_after)}
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=429,
            content={"detail": message, "retry_after": decision.retry_after},
            headers=headers,
        )
    return _page(
        request,
        result,
        status_code=429,
        error=message,
        headers=headers,
    )


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"result": None, "schema_catalog": SCHEMA_CATALOG},
    )


@router.post("/query", response_class=HTMLResponse, include_in_schema=False)
async def submit_query(request: Request, user_input: str = Form(...)):
    if not user_input.strip():
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={"result": None, "error": "Enter a question to continue."},
            status_code=422,
        )
    decision = _check_rate_limit(request)
    if not decision.allowed:
        return _rate_limited_response(request, decision)
    result = await start_query(request.app.state.graph, user_input)
    return _page(request, result)


@router.post(
    "/threads/{thread_id}/clarification",
    response_class=HTMLResponse,
    include_in_schema=False,
)
async def submit_clarification(
    request: Request,
    thread_id: str,
    answer: str = Form(...),
):
    if not answer.strip():
        try:
            result = await get_thread_status(request.app.state.graph, thread_id)
        except LookupError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "result": result,
                "error": "Enter a clarification answer to continue.",
            },
            status_code=422,
        )
    decision = _check_rate_limit(request)
    if not decision.allowed:
        try:
            result = await get_thread_status(request.app.state.graph, thread_id)
        except LookupError:
            result = None
        return _rate_limited_response(request, decision, result)
    try:
        result = await resume_clarification(request.app.state.graph, thread_id, answer)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return _page(request, result)


@router.get(
    "/threads/{thread_id}", response_class=HTMLResponse, include_in_schema=False
)
async def show_thread(request: Request, thread_id: str):
    try:
        result = await get_thread_status(request.app.state.graph, thread_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return _page(request, result)


@router.post(
    "/api/queries",
    response_model=WorkflowResponse,
    tags=["workflow"],
)
async def create_query(request: Request, payload: QueryRequest):
    decision = _check_rate_limit(request)
    if not decision.allowed:
        return _rate_limited_response(request, decision)
    return await start_query(request.app.state.graph, payload.user_input)


@router.post("/api/queries/stream", tags=["workflow"])
async def create_query_stream(request: Request, payload: QueryRequest):
    decision = _check_rate_limit(request)
    if not decision.allowed:
        return _rate_limited_response(request, decision)
    return _event_stream(stream_query(request.app.state.graph, payload.user_input))


@router.post("/api/threads/{thread_id}/clarification/stream", tags=["workflow"])
async def answer_clarification_stream(request: Request, thread_id: str, payload: ClarificationRequest):
    decision = _check_rate_limit(request)
    if not decision.allowed:
        return _rate_limited_response(request, decision)
    try:
        events = stream_clarification(request.app.state.graph, thread_id, payload.answer)
        # Validate thread state before committing the streaming response.
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = await request.app.state.graph.aget_state(config)
        if not snapshot.values:
            raise LookupError("Conversation thread was not found.")
        if not any(task.interrupts for task in snapshot.tasks):
            raise RuntimeError("This conversation is not waiting for clarification.")
        return _event_stream(events)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post(
    "/api/threads/{thread_id}/clarification",
    response_model=WorkflowResponse,
    tags=["workflow"],
)
async def answer_clarification(
    request: Request,
    thread_id: str,
    payload: ClarificationRequest,
):
    decision = _check_rate_limit(request)
    if not decision.allowed:
        return _rate_limited_response(request, decision)
    try:
        return await resume_clarification(
            request.app.state.graph, thread_id, payload.answer
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get(
    "/api/threads/{thread_id}",
    response_model=WorkflowResponse,
    tags=["workflow"],
)
async def read_thread(request: Request, thread_id: str):
    try:
        return await get_thread_status(request.app.state.graph, thread_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
