from pydantic import BaseModel


class FinalResponse(BaseModel):
    response: str
