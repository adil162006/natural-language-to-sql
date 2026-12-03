from pydantic import BaseModel, Field, field_validator


class Clarification(BaseModel):
    is_ambiguous: bool
    clarification_question: str | None = None


class ClarificationAnswer(BaseModel):
    """Validated user input used to resume an ambiguity interrupt."""

    answer: str = Field(min_length=1, max_length=2000)

    @field_validator("answer")
    @classmethod
    def trim_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Please provide a non-empty clarification answer.")
        return value
