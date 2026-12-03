"""Generate a PostgreSQL query, incorporating automated review feedback."""

from llm.sql_generation import sql_generator_llm
from prompts.sql_generation import SQL_GENERATOR_SYSTEM_PROMPT
from schemas.sql_generation import SQLGeneration
from workflow.state import State


async def sql_generator(state: State) -> dict:
    structured_llm = sql_generator_llm.with_structured_output(
        SQLGeneration,
        method="json_schema",
    )
    previous_query = state.get("sql_query", "")
    review = state.get("review")
    feedback = review.feedback if review else ""
    prompt = (
        f"{SQL_GENERATOR_SYSTEM_PROMPT}\n\n"
        f"database schema:\n{state['schema']}\n\n"
        f"user request, including clarifications:\n{state['user_input']}\n\n"
        f"schema understanding:\n{state.get('schema_understanding')}\n\n"
        f"relevant tables:\n{state.get('relevant_tables', [])}\n\n"
        f"relevant schema context:\n{state.get('schema_context', {})}\n\n"
        f"previous SQL to correct (if any):\n{previous_query}\n\n"
        f"reviewer feedback (if any):\n{feedback}"
    )
    result = await structured_llm.ainvoke(prompt)
    return {"sql_query": result.sql_query}
