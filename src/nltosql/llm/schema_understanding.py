from langchain_groq import ChatGroq

schema_understanding_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.0,
)
