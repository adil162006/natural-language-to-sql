from typing import TypedDict,Annotated
from langgraph.graph.message import add_messages
from schemas.clarification import Clarification
from schemas.sql_generation import SQLGeneration
from schemas.sql_review import SQLReview

class State(TypedDict):
    user_input: str
    schema: dict
    relevant_tables: list[str]
    schema_context: dict
    clarification:Clarification
    sql_query: SQLGeneration | dict | str
    query_results: list[dict]
    review: SQLReview
    final_response: str
    messages: Annotated[list, add_messages]
