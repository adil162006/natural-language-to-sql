"""Typed values passed between workflow nodes."""

from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from schemas.clarification import Clarification
from schemas.schema_understanding import SchemaUnderstanding
from schemas.sql_review import SQLReview


class State(TypedDict):
    # These fields are supplied when a new conversation starts.
    user_input: str
    schema: dict
    messages: Annotated[list[AnyMessage], add_messages]

    # These values are added as the graph advances.
    schema_understanding: NotRequired[SchemaUnderstanding]
    relevant_tables: NotRequired[list[str]]
    schema_context: NotRequired[dict]
    clarification: NotRequired[Clarification]
    clarification_count: NotRequired[int]
    last_clarification_answer: NotRequired[str]
    sql_query: NotRequired[str]
    review: NotRequired[SQLReview]
    review_attempts: NotRequired[int]
    query_results: NotRequired[list[dict]]
    final_response: NotRequired[str]
    workflow_error: NotRequired[str]
