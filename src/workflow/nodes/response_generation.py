"""Turn database rows into the user-facing natural language answer."""

from llm.response_generation import response_generator_llm
from prompts.response_generation import RESPONSE_GENERATOR_SYSTEM_PROMPT
from schemas.final_response import FinalResponse
from workflow.state import State


async def response_generator(state: State) -> dict:
    structured_llm = response_generator_llm.with_structured_output(
        FinalResponse,
        method="json_schema",
    )
    prompt = (
        f"{RESPONSE_GENERATOR_SYSTEM_PROMPT}\n\n"
        f"user request:\n{state['user_input']}\n\n"
        f"generated SQL:\n{state.get('sql_query', '')}\n\n"
        f"SQL output:\n{state.get('query_results', [])}"
    )
    result = await structured_llm.ainvoke(prompt)
    return {"final_response": result.response}
