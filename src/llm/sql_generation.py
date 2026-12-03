from dotenv import load_dotenv

load_dotenv()
from langchain_groq import ChatGroq

sql_generator_llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.0,
)
