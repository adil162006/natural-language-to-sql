"""Isolated node tests using small handcrafted state dictionaries."""

import asyncio
from unittest import TestCase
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
        "schema": {"tables": ["users", "orders"]},
        "schema_context": {"users": ["id", "name"], "orders": ["user_id", "total"]},
        "relevant_tables": ["users", "orders"],
        "query_results": [{"name": "Ada", "total": 42}],
    }


class NodeInputTests(TestCase):
    def test_schema_understanding_two_states(self):
        expected = SchemaUnderstanding(
            intent="list users", relevant_tables=["users"], is_ambiguous=False
        )
        llm = Mock()
        llm.with_structured_output.return_value.invoke.return_value = expected
        with patch.object(schema_understanding, "schema_understanding_llm", llm):
            for question in ("List all users", "Show registered users"):
                result = schema_understanding.schema_understanding(base_state(question))
                self.assertEqual(result, {"schema_understanding": expected})


    def test_ambiguity_two_states(self):
        expected = Clarification(is_ambiguous=False)
        llm = Mock()
        llm.with_structured_output.return_value.invoke.return_value = expected
        with patch.object(clarification, "clarification_llm", llm):
            for question in ("Show users", "List orders"):
                self.assertEqual(clarification.ambiguity(base_state(question)), {"clarification": expected})


    def test_sql_generator_two_states(self):
        expected = SQLGeneration(sql_query="SELECT id FROM users")
        llm = Mock()
        llm.with_structured_output.return_value.invoke.return_value = expected
        with patch.object(sql_generation, "sql_generator_llm", llm):
            for question in ("List users", "Show user ids"):
                self.assertEqual(sql_generation.sql_generator(base_state(question)), {"sql_query": expected})


    def test_sql_reviewer_two_states(self):
        expected = SQLReview(is_valid=True, feedback="Read-only query")
        llm = Mock()
        llm.with_structured_output.return_value.invoke.return_value = expected
        with patch.object(sql_review, "sql_reviewer_llm", llm):
            for question in ("List users", "Show user ids"):
                self.assertEqual(sql_review.sql_reviewer(base_state(question)), {"review": expected})


    def test_sql_executor_two_states(self):
        rows = [{"id": 1}]
        with patch.object(sql_executor, "execute_read_query", new=AsyncMock(return_value=rows)) as execute:
            first = {"review": {"is_valid": True}, "sql_query": {"sql_query": "SELECT id FROM users"}}
            second = {"review": SQLReview(is_valid=True, feedback="ok"), "sql_query": SQLGeneration(sql_query="SELECT id FROM users")}
            self.assertEqual(asyncio.run(sql_executor.sql_executor(first)), {"query_results": rows})
            self.assertEqual(asyncio.run(sql_executor.sql_executor(second)), {"query_results": rows})
            self.assertEqual(execute.await_count, 2)


    def test_sql_executor_rejects_unreviewed_state(self):
        state = {"review": {"is_valid": False}, "sql_query": "SELECT 1"}
        with self.assertRaisesRegex(ValueError, "pass SQL review"):
            asyncio.run(sql_executor.sql_executor(state))


    def test_response_generator_two_states(self):
        expected = FinalResponse(response="There is one user.")
        llm = Mock()
        llm.with_structured_output.return_value.invoke.return_value = expected
        with patch.object(response_generation, "response_generator_llm", llm):
            for question in ("How many users?", "Show user count"):
                self.assertEqual(response_generation.response_generator(base_state(question)), {
                    "final_response": expected
                })
