from database.db import execute_read_query
from workflow.state import State


async def sql_executor(state: State) -> dict:
    """Run the generated read-only query and store its rows in workflow state."""
    review = state.get("review")
    is_valid = (
        review.get("is_valid")
        if isinstance(review, dict)
        else getattr(review, "is_valid", False)
    )
    if not is_valid:
        raise ValueError(
            "The SQL query must pass SQL review before it can be executed."
        )

    sql_query = state.get("sql_query")
    if not sql_query:
        raise ValueError("No SQL query is available to execute.")

    # with_structured_output returns a Pydantic SQLGeneration object; tolerate
    # dictionaries and strings as well so state remains easy to resume/serialize.
    if hasattr(sql_query, "sql_query"):
        sql_query = sql_query.sql_query
    elif isinstance(sql_query, dict):
        sql_query = sql_query.get("sql_query")

    if not isinstance(sql_query, str) or not sql_query.strip():
        raise ValueError("The generated SQL query is empty or invalid.")

    rows = await execute_read_query(sql_query)
    return {"query_results": rows}
