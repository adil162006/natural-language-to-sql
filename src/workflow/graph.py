"""Build the NL-to-SQL workflow and its conditional loops."""

from langgraph.graph import END, START, StateGraph

from workflow.nodes.clarification import ambiguity, ask_for_clarification
from workflow.nodes.response_generation import response_generator
from workflow.nodes.schema_understanding import schema_understanding
from workflow.nodes.sql_executor import sql_executor
from workflow.nodes.sql_generation import sql_generator
from workflow.nodes.sql_review import sql_reviewer
from workflow.state import State

MAX_SQL_REVIEW_ATTEMPTS = 3


def _is_valid_review(state: State) -> bool:
    review = state.get("review")
    if isinstance(review, dict):
        return bool(review.get("is_valid"))
    return bool(review and review.is_valid)


def _after_ambiguity(state: State) -> str:
    """Send ambiguous requests to the human; clear requests proceed to SQL."""
    clarification = state["clarification"]
    return "ask_for_clarification" if clarification.is_ambiguous else "sql_generator"


def _after_review(state: State) -> str:
    """Execute approved SQL, retry rejected SQL, and stop after bounded retries."""
    if _is_valid_review(state):
        return "sql_executor"
    if state.get("review_attempts", 0) < MAX_SQL_REVIEW_ATTEMPTS:
        return "sql_generator"
    return "review_failure"


def _review_failure(state: State) -> dict:
    review = state.get("review")
    feedback = review.feedback if review else "The SQL query did not pass review."
    return {
        "workflow_error": (
            f"Could not produce an approved query after "
            f"{MAX_SQL_REVIEW_ATTEMPTS} attempts. Latest feedback: {feedback}"
        )
    }


def build_graph(checkpointer=None):
    """Compile the graph with an optional LangGraph checkpointer."""
    builder = StateGraph(State)
    builder.add_node("schema_understanding", schema_understanding)
    builder.add_node("ambiguity", ambiguity)
    builder.add_node("ask_for_clarification", ask_for_clarification)
    builder.add_node("sql_generator", sql_generator)
    builder.add_node("sql_reviewer", sql_reviewer)
    builder.add_node("sql_executor", sql_executor)
    builder.add_node("response_generator", response_generator)
    builder.add_node("review_failure", _review_failure)

    builder.add_edge(START, "schema_understanding")
    builder.add_edge("schema_understanding", "ambiguity")
    builder.add_conditional_edges(
        "ambiguity",
        _after_ambiguity,
        ["ask_for_clarification", "sql_generator"],
    )
    # Once the user answers, re-read the complete clarified request from the start.
    builder.add_edge("ask_for_clarification", "schema_understanding")
    builder.add_edge("sql_generator", "sql_reviewer")
    builder.add_conditional_edges(
        "sql_reviewer",
        _after_review,
        ["sql_executor", "sql_generator", "review_failure"],
    )
    builder.add_edge("sql_executor", "response_generator")
    builder.add_edge("response_generator", END)
    builder.add_edge("review_failure", END)
    return builder.compile(checkpointer=checkpointer)
