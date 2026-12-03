"""Node unit tests use mocked models and database calls."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

from schemas.clarification import Clarification
from schemas.final_response import FinalResponse
from schemas.schema_understanding import SchemaUnderstanding
from schemas.sql_generation import SQLGeneration
from schemas.sql_review import SQLReview
from workflow.nodes import (
    clarification,
    response_generation,
    schema_understanding,
    sql_executor,
    sql_generation,
    sql_review,
)


def base_state(user_input: str) -> dict:
    return {
        "user_input": user_input,
        "schema": {
            "tables": {
                "users": {"id": {"type": "integer"}, "name": {"type": "text"}},
                "orders": {
                    "user_id": {"type": "integer"},
                    "total": {"type": "numeric"},
                },
            },
            "relationships": ["orders.user_id > users.id"],
        },
        "schema_understanding": SchemaUnderstanding(
            intent="find users", relevant_tables=["users"], is_ambiguous=False
        ),
        "schema_context": {"tables": {"users": {"id": {"type": "integer"}}}},
        "relevant_tables": ["users"],
        "query_results": [{"name": "Ada", "total": 42}],
    }


class NodeInputTests(IsolatedAsyncioTestCase):
    async def test_schema_understanding_returns_typed_result_and_context(self):
        expected = SchemaUnderstanding(
            intent="list users", relevant_tables=["users"], is_ambiguous=False
        )
        llm = Mock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=expected
        )
        with patch.object(schema_understanding, "schema_understanding_llm", llm):
            result = await schema_understanding.schema_understanding(
                base_state("List users")
            )
        self.assertEqual(result["schema_understanding"], expected)
        self.assertEqual(result["relevant_tables"], ["users"])
        self.assertIn("users", result["schema_context"]["tables"])

    async def test_ambiguity_uses_schema_understanding_output(self):
        expected = Clarification(
            is_ambiguous=True, clarification_question="Which user?"
        )
        llm = Mock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=expected
        )
        with patch.object(clarification, "clarification_llm", llm):
            result = await clarification.ambiguity(base_state("Show the top user"))
        self.assertEqual(result, {"clarification": expected})
        prompt = llm.with_structured_output.return_value.ainvoke.await_args.args[0]
        self.assertIn("schema understanding output", prompt)

    async def test_sql_generator_passes_previous_review_feedback(self):
        expected = SQLGeneration(sql_query="SELECT id FROM users")
        llm = Mock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=expected
        )
        state = base_state("List users")
        state.update(
            sql_query="SELECT missing FROM users",
            review=SQLReview(is_valid=False, feedback="Use the id column."),
        )
        with patch.object(sql_generation, "sql_generator_llm", llm):
            result = await sql_generation.sql_generator(state)
        self.assertEqual(result, {"sql_query": expected.sql_query})
        prompt = llm.with_structured_output.return_value.ainvoke.await_args.args[0]
        self.assertIn("Use the id column.", prompt)
        self.assertIn("SELECT missing FROM users", prompt)

    async def test_sql_reviewer_includes_query_and_counts_attempts(self):
        expected = SQLReview(is_valid=True, feedback="Read-only query")
        llm = Mock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=expected
        )
        state = base_state("List users")
        state.update(sql_query="SELECT id FROM users", review_attempts=1)
        with patch.object(sql_review, "sql_reviewer_llm", llm):
            result = await sql_review.sql_reviewer(state)
        self.assertEqual(result, {"review": expected, "review_attempts": 2})
        prompt = llm.with_structured_output.return_value.ainvoke.await_args.args[0]
        self.assertIn("SELECT id FROM users", prompt)

    async def test_sql_executor_accepts_valid_review_and_rejects_invalid(self):
        rows = [{"id": 1}]
        with patch.object(
            sql_executor, "execute_read_query", new=AsyncMock(return_value=rows)
        ) as execute:
            state = {
                "review": SQLReview(is_valid=True, feedback="ok"),
                "sql_query": "SELECT id FROM users",
            }
            self.assertEqual(
                await sql_executor.sql_executor(state), {"query_results": rows}
            )
            self.assertEqual(execute.await_count, 1)

        with self.assertRaisesRegex(ValueError, "pass SQL review"):
            await sql_executor.sql_executor(
                {
                    "review": SQLReview(is_valid=False, feedback="unsafe"),
                    "sql_query": "SELECT 1",
                }
            )

    async def test_response_generator_returns_string(self):
        llm = Mock()
        llm.with_structured_output.return_value.ainvoke = AsyncMock(
            return_value=FinalResponse(response="There is one user.")
        )
        with patch.object(response_generation, "response_generator_llm", llm):
            result = await response_generation.response_generator(
                base_state("How many users?")
            )
        self.assertEqual(result, {"final_response": "There is one user."})
