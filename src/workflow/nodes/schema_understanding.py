"""Understand the request and select schema details needed by later nodes."""

from llm.schema_understanding import schema_understanding_llm
from prompts.schema_understanding import SCHEMA_UNDERSTANDING_SYSTEM_PROMPT
from schemas.schema_understanding import SchemaUnderstanding
from workflow.state import State


async def schema_understanding(state: State) -> dict:
    structured_llm = schema_understanding_llm.with_structured_output(
        SchemaUnderstanding,
        method="json_schema",
    )
    result = await structured_llm.ainvoke(
        f"{SCHEMA_UNDERSTANDING_SYSTEM_PROMPT}\n\n"
        f"database schema:\n{state['schema']}\n\n"
        f"user query:\n{state['user_input']}"
    )

    tables = state["schema"].get("tables", state["schema"])
    selected_tables = {
        name: tables[name] for name in result.relevant_tables if name in tables
    }
    return {
        "schema_understanding": result,
        "relevant_tables": list(selected_tables),
        "schema_context": {
            "tables": selected_tables,
            "relationships": state["schema"].get("relationships", []),
        },
    }
