from pydantic import BaseModel


class Clarification(BaseModel):
    is_ambiguous: bool
    clarification_question: str | None = None
