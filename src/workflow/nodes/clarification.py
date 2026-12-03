"""Classify ambiguity and collect clarification through a resumable interrupt."""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import interrupt

from llm.clarification import clarification_llm
from prompts.clarification import CLARIFICATION_SYSTEM_PROMPT
from schemas.clarification import Clarification, ClarificationAnswer
from workflow.state import State


async def ambiguity(state: State) -> dict:
    structured_llm = clarification_llm.with_structured_output(
        Clarification,
        method="json_schema",
    )
    result = await structured_llm.ainvoke(
        f"{CLARIFICATION_SYSTEM_PROMPT}\n\n"
        f"database schema:\n{state['schema']}\n\n"
        f"schema understanding output:\n{state['schema_understanding']}\n\n"
        f"user query:\n{state['user_input']}"
    )
    return {"clarification": result}


def ask_for_clarification(state: State) -> dict:
    """Pause for the user's answer, then add it to the request context."""
    question = state["clarification"].clarification_question
    if not question:
        question = "Could you clarify what you mean so I can answer accurately?"

    # The interrupt response is validated before it is returned to this node.
    answer = interrupt(
        {"kind": "clarification", "question": question},
        response_schema=ClarificationAnswer,
    )
    answer_text = answer.answer.strip()
    if not answer_text:
        raise ValueError("Please provide a non-empty clarification answer.")

    # LangGraph re-runs this node after resume; keep the interrupt before updates.
    updated_input = f"{state['user_input']}\nClarification: {answer_text}"
    return {
        "user_input": updated_input,
        "last_clarification_answer": answer_text,
        "clarification_count": state.get("clarification_count", 0) + 1,
        "messages": [AIMessage(content=question), HumanMessage(content=answer_text)],
    }
