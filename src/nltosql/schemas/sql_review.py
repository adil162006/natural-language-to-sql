from pydantic import BaseModel


class SQLReview(BaseModel):
    is_valid: bool
    feedback: str
