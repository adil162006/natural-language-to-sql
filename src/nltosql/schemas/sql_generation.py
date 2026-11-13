from pydantic import BaseModel


class SQLGeneration(BaseModel):
    sql_query: str
