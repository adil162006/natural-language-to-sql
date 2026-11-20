from llm.response_generation import response_generator_llm
from prompts.response_generation import RESPONSE_GENERATOR_SYSTEM_PROMPT
from schemas.final_response import FinalResponse
from workflow.state import State


def response_generator(state: State):
    structured_llm = response_generator_llm.with_structured_output(
        FinalResponse
    )
    promts=(
        f"{RESPONSE_GENERATOR_SYSTEM_PROMPT}\n\n"
        f"user input {state['user_input']}"
        f"sql output{state['query_results']}\n\n"
    )
    result = structured_llm.invoke(promts)
    return{"final_response":result}

