from pydantic import BaseModel


class SchemaUnderstanding(BaseModel):
    intent: str
    relevant_tables: list[str]
    is_ambiguous: bool
    clarification_question: str | None = None
