from nltosql.llm.schema_understanding import schema_understanding_llm
from nltosql.prompts.schema_understanding import SCHEMA_UNDERSTANDING_SYSTEM_PROMPT
from nltosql.schemas.schema_understanding import SchemaUnderstanding
from nltosql.workflow.state import State


def schema_understanding(state: State) -> dict:
    structured_llm = schema_understanding_llm.with_structured_output(
        SchemaUnderstanding
    )
    prompt = (
        f"{SCHEMA_UNDERSTANDING_SYSTEM_PROMPT}\n\n"
        f"database schema \n {state['schema']} \n\n"
        f"user query {state['user_input']}"
    )
    result = structured_llm.invoke(prompt)

    return {"schema_understanding": result}

