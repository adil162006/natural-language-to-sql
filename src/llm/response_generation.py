from dotenv import load_dotenv

load_dotenv()
from langchain_groq import ChatGroq

response_generator_llm = ChatGroq(
    model="openai/gpt-oss-20b",
    temperature=0.3,
)
