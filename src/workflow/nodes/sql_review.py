from llm.sql_review import sql_reviewer_llm
from prompts.sql_review import SQL_REVIEWER_SYSTEM_PROMPT
from schemas.sql_review import SQLReview
from workflow.state import State


def sql_reviewer(state: State):
    structured_llm = sql_reviewer_llm.with_structured_output(
        SQLReview
    )
    prompt= (
    f"{SQL_REVIEWER_SYSTEM_PROMPT}"
        f"database schema \n {state['schema']} \n\n"
        f"user query {state['user_input']}\n\n"
        f"schema context {state['schema_context']}\n\n"
        f"relevant tables {state['relevant_tables']}\n\n" 
        )
    result = structured_llm.invoke(prompt)
    return {"review":result}
