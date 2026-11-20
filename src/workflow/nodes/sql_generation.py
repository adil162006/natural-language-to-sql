from llm.sql_generation import sql_generator_llm
from prompts.sql_generation import SQL_GENERATOR_SYSTEM_PROMPT
from schemas.sql_generation import SQLGeneration
from workflow.state import State


def sql_generator(state: State):
    strucutred_llm = sql_generator_llm.with_structured_output(
        SQLGeneration
    )
    prompt= (
        f"{SQL_GENERATOR_SYSTEM_PROMPT}"
        f"database schema \n {state['schema']} \n\n"
        f"user query {state['user_input']}\n\n"
        f"schema context {state['schema_context']}\n\n"
        f"relevant tables {state['relevant_tables']}\n\n" 
    )
    result = strucutred_llm.invoke(prompt)
    return {"sql_query":result}
