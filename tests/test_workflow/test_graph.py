"""Workflow integration tests with mocked LLM and database boundaries."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from database.schema_parser import SCHEMA
from schemas.clarification import Clarification
from schemas.final_response import FinalResponse
from schemas.schema_understanding import SchemaUnderstanding
from schemas.sql_generation import SQLGeneration
from schemas.sql_review import SQLReview
from workflow.graph import build_graph
from workflow.nodes import (
    clarification,
    response_generation,
    schema_understanding,
    sql_executor,
    sql_generation,
    sql_review,
)


def structured_llm(*results):
    """Build the mock shape returned by ChatModel.with_structured_output."""
    llm = Mock()
    llm.with_structured_output.return_value.ainvoke = AsyncMock(side_effect=results)
    return llm


class GraphFlowTests(IsolatedAsyncioTestCase):
    async def test_ambiguity_pauses_resumes_then_retries_sql_review(self):
        schema_results = [
            SchemaUnderstanding(
                intent="find top customer",
                relevant_tables=["users", "orders"],
                is_ambiguous=True,
                clarification_question="Rank by spending or order count?",
            ),
            SchemaUnderstanding(
                intent="find top customer by spending",
                relevant_tables=["users", "orders"],
                is_ambiguous=False,
            ),
        ]
        ambiguity_results = [
            Clarification(
                is_ambiguous=True,
                clarification_question="Rank by spending or order count?",
            ),
            Clarification(is_ambiguous=False),
        ]
        schema_llm = structured_llm(*schema_results)
        ambiguity_llm = structured_llm(*ambiguity_results)
        generator_llm = structured_llm(
            SQLGeneration(sql_query="SELECT missing FROM users"),
            SQLGeneration(sql_query="SELECT users.id FROM users"),
        )
        reviewer_llm = structured_llm(
            SQLReview(is_valid=False, feedback="Use a real column."),
            SQLReview(is_valid=True, feedback="Read-only and valid."),
        )
        response_llm = structured_llm(FinalResponse(response="Ada spent the most."))
        rows = [{"id": 1, "name": "Ada", "total_spent": 100}]
        graph = build_graph(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "ambiguous-flow-test"}}

        with (
            patch.object(schema_understanding, "schema_understanding_llm", schema_llm),
            patch.object(clarification, "clarification_llm", ambiguity_llm),
            patch.object(sql_generation, "sql_generator_llm", generator_llm),
            patch.object(sql_review, "sql_reviewer_llm", reviewer_llm),
            patch.object(response_generation, "response_generator_llm", response_llm),
            patch.object(
                sql_executor, "execute_read_query", new=AsyncMock(return_value=rows)
            ) as execute,
        ):
            paused = await graph.ainvoke(
                {
                    "user_input": "Find the top customer",
                    "schema": SCHEMA,
                    "messages": [HumanMessage(content="Find the top customer")],
                    "clarification_count": 0,
                    "review_attempts": 0,
                },
                config=config,
            )
            self.assertIn("__interrupt__", paused)
            self.assertEqual(
                paused["__interrupt__"][0].value["question"],
                "Rank by spending or order count?",
            )

            completed = await graph.ainvoke(
                Command(resume={"answer": "By total spending"}),
                config=config,
            )

        self.assertEqual(completed["final_response"], "Ada spent the most.")
        self.assertEqual(completed["review_attempts"], 2)
        self.assertEqual(completed["query_results"], rows)
        self.assertIn("Clarification: By total spending", completed["user_input"])
        self.assertEqual(execute.await_count, 1)
        self.assertEqual(
            generator_llm.with_structured_output.return_value.ainvoke.await_count, 2
        )
        corrected_prompt = (
            generator_llm.with_structured_output.return_value.ainvoke.await_args_list[
                1
            ].args[0]
        )
        self.assertIn("Use a real column.", corrected_prompt)

    async def test_repeated_invalid_review_stops_without_execution(self):
        schema = SchemaUnderstanding(
            intent="list users", relevant_tables=["users"], is_ambiguous=False
        )
        generator_llm = structured_llm(
            SQLGeneration(sql_query="SELECT 1"),
            SQLGeneration(sql_query="SELECT 2"),
            SQLGeneration(sql_query="SELECT 3"),
        )
        graph = build_graph(checkpointer=InMemorySaver())
        with (
            patch.object(
                schema_understanding, "schema_understanding_llm", structured_llm(schema)
            ),
            patch.object(
                clarification,
                "clarification_llm",
                structured_llm(Clarification(is_ambiguous=False)),
            ),
            patch.object(sql_generation, "sql_generator_llm", generator_llm),
            patch.object(
                sql_review,
                "sql_reviewer_llm",
                structured_llm(
                    SQLReview(is_valid=False, feedback="Try again."),
                    SQLReview(is_valid=False, feedback="Still invalid."),
                    SQLReview(is_valid=False, feedback="Final rejection."),
                ),
            ),
            patch.object(
                sql_executor, "execute_read_query", new=AsyncMock()
            ) as execute,
        ):
            result = await graph.ainvoke(
                {
                    "user_input": "List users",
                    "schema": SCHEMA,
                    "messages": [HumanMessage(content="List users")],
                    "review_attempts": 0,
                },
                config={"configurable": {"thread_id": "retry-limit-test"}},
            )
        self.assertEqual(result["review_attempts"], 3)
        self.assertIn("Final rejection.", result["workflow_error"])
        execute.assert_not_awaited()
