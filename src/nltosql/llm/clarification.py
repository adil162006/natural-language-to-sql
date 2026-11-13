from langchain_groq import ChatGroq

clarification_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.1,
)
