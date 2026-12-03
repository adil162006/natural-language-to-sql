"""Review each generated SQL query and count automated review attempts."""

from llm.sql_review import sql_reviewer_llm
from prompts.sql_review import SQL_REVIEWER_SYSTEM_PROMPT
from schemas.sql_review import SQLReview
from workflow.state import State


async def sql_reviewer(state: State) -> dict:
    structured_llm = sql_reviewer_llm.with_structured_output(
        SQLReview,
        method="json_schema",
    )
    prompt = (
        f"{SQL_REVIEWER_SYSTEM_PROMPT}\n\n"
        f"database schema:\n{state['schema']}\n\n"
        f"user request, including clarifications:\n{state['user_input']}\n\n"
        f"schema understanding:\n{state.get('schema_understanding')}\n\n"
        f"relevant schema context:\n{state.get('schema_context', {})}\n\n"
        f"generated SQL query:\n{state.get('sql_query', '')}"
    )
    result = await structured_llm.ainvoke(prompt)
    return {
        "review": result,
        "review_attempts": state.get("review_attempts", 0) + 1,
    }
