from llm.clarification import clarification_llm
from prompts.clarification import CLARIFICATION_SYSTEM_PROMPT
from schemas.clarification import Clarification
from workflow.state import State


def ambiguity(state: State):
    structured_llm = clarification_llm.with_structured_output(
        Clarification
    )
    prompt=(
        f"{CLARIFICATION_SYSTEM_PROMPT}\n"
        f"database schema \n {state['schema']} \n\n"
        f"user query {state['user_input']}"
    )
    result = structured_llm.invoke(prompt)
    return {"clarification":result}
