"""Translate HTTP actions into LangGraph runs and resumptions."""

from uuid import uuid4

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from api.models import WorkflowResponse
from database.schema_parser import SCHEMA


def thread_config(thread_id: str) -> dict:
    """Build the required stable checkpoint key for a conversation."""
    return {"configurable": {"thread_id": thread_id}}


def _response_from_state(
    thread_id: str, state: dict, interrupts=()
) -> WorkflowResponse:
    if interrupts:
        interrupt_value = interrupts[0].value
        question = (
            interrupt_value.get("question")
            if isinstance(interrupt_value, dict)
            else str(interrupt_value)
        )
        return WorkflowResponse(
            thread_id=thread_id,
            status="awaiting_clarification",
            user_input=state.get("user_input"),
            question=question,
            sql_query=state.get("sql_query"),
        )

    if state.get("workflow_error"):
        return WorkflowResponse(
            thread_id=thread_id,
            status="failed",
            user_input=state.get("user_input"),
            error=state["workflow_error"],
            sql_query=state.get("sql_query"),
        )
    if state.get("final_response"):
        return WorkflowResponse(
            thread_id=thread_id,
            status="completed",
            user_input=state.get("user_input"),
            final_response=state["final_response"],
            sql_query=state.get("sql_query"),
            query_results=state.get("query_results", []),
        )
    return WorkflowResponse(
        thread_id=thread_id, status="running", user_input=state.get("user_input")
    )


async def start_query(graph, user_input: str) -> WorkflowResponse:
    thread_id = str(uuid4())
    initial_state = _initial_state(user_input)
    result = await graph.ainvoke(initial_state, config=thread_config(thread_id))
    return _response_from_state(thread_id, result, result.get("__interrupt__", ()))


def _initial_state(user_input: str) -> dict:
    return {
        "user_input": user_input.strip(),
        "schema": SCHEMA,
        "messages": [HumanMessage(content=user_input.strip())],
        "clarification_count": 0,
        "review_attempts": 0,
    }


async def stream_query(graph, user_input: str):
    """Yield node updates while a new workflow is running, then its response."""
    thread_id = str(uuid4())
    config = thread_config(thread_id)
    nodes = {"schema_understanding", "ambiguity", "ask_for_clarification", "sql_generator", "sql_reviewer", "sql_executor", "response_generator", "review_failure"}
    async for event in graph.astream_events(_initial_state(user_input), config=config, version="v2"):
        if event.get("event") == "on_chain_start" and event.get("name") in nodes:
            yield {"type": "node", "node": event["name"], "thread_id": thread_id}
    snapshot = await graph.aget_state(config)
    interrupts = tuple(interrupt for task in snapshot.tasks for interrupt in task.interrupts)
    yield {"type": "result", "result": _response_from_state(thread_id, snapshot.values, interrupts).model_dump()}


async def stream_clarification(graph, thread_id: str, answer: str):
    """Yield node updates while a paused workflow resumes."""
    config = thread_config(thread_id)
    snapshot = await graph.aget_state(config)
    if not snapshot.values:
        raise LookupError("Conversation thread was not found.")
    if not any(task.interrupts for task in snapshot.tasks):
        raise RuntimeError("This conversation is not waiting for clarification.")
    nodes = {"schema_understanding", "ambiguity", "ask_for_clarification", "sql_generator", "sql_reviewer", "sql_executor", "response_generator", "review_failure"}
    async for event in graph.astream_events(Command(resume={"answer": answer.strip()}), config=config, version="v2"):
        if event.get("event") == "on_chain_start" and event.get("name") in nodes:
            yield {"type": "node", "node": event["name"], "thread_id": thread_id}
    snapshot = await graph.aget_state(config)
    interrupts = tuple(interrupt for task in snapshot.tasks for interrupt in task.interrupts)
    yield {"type": "result", "result": _response_from_state(thread_id, snapshot.values, interrupts).model_dump()}


async def resume_clarification(graph, thread_id: str, answer: str) -> WorkflowResponse:
    config = thread_config(thread_id)
    snapshot = await graph.aget_state(config)
    if not snapshot.values:
        raise LookupError("Conversation thread was not found.")
    if not any(task.interrupts for task in snapshot.tasks):
        raise RuntimeError("This conversation is not waiting for clarification.")

    result = await graph.ainvoke(
        Command(resume={"answer": answer.strip()}),
        config=config,
    )
    return _response_from_state(thread_id, result, result.get("__interrupt__", ()))


async def get_thread_status(graph, thread_id: str) -> WorkflowResponse:
    snapshot = await graph.aget_state(thread_config(thread_id))
    if not snapshot.values:
        raise LookupError("Conversation thread was not found.")
    interrupts = tuple(
        interrupt for task in snapshot.tasks for interrupt in task.interrupts
    )
    return _response_from_state(thread_id, snapshot.values, interrupts)
