from langchain_groq import ChatGroq

sql_generator_llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.0,
)
