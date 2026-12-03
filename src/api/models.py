"""Request and response models for the public HTTP API."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class QueryRequest(BaseModel):
    user_input: str = Field(min_length=1, max_length=4000)

    @field_validator("user_input")
    @classmethod
    def trim_user_input(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a question to continue.")
        return value


class ClarificationRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)

    @field_validator("answer")
    @classmethod
    def trim_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Enter a clarification answer to continue.")
        return value


class WorkflowResponse(BaseModel):
    thread_id: str
    status: Literal["awaiting_clarification", "completed", "failed", "running"]
    user_input: str | None = None
    question: str | None = None
    final_response: str | None = None
    sql_query: str | None = None
    query_results: list[dict] | None = None
    error: str | None = None
