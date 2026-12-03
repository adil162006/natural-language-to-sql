"""HTTP smoke tests for server-rendered pages and JSON endpoints."""

from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from starlette.datastructures import State

from api.models import WorkflowResponse
from api.rate_limit import TokenBucketLimiter
from api.routes import _check_rate_limit
from schemas.clarification import Clarification
from schemas.final_response import FinalResponse
from schemas.schema_understanding import SchemaUnderstanding
from schemas.sql_generation import SQLGeneration
from schemas.sql_review import SQLReview
from src.main import app
from workflow.nodes import (
    clarification,
    response_generation,
    schema_understanding,
    sql_executor,
    sql_generation,
    sql_review,
)


def structured_llm(*results):
    llm = Mock()
    llm.with_structured_output.return_value.ainvoke = AsyncMock(side_effect=results)
    return llm


class RouteTests(TestCase):
    def setUp(self):
        # Keep route tests isolated from the production default bucket settings.
        app.state.rate_limiter = TokenBucketLimiter(capacity=100, refill_rate=100 / 60)

    def test_rate_limiter_is_created_if_app_state_does_not_have_one(self):
        request = SimpleNamespace(
            app=SimpleNamespace(state=State({})),
            client=SimpleNamespace(host="127.0.0.1"),
        )

        decision = _check_rate_limit(request)

        self.assertTrue(decision.allowed)
        self.assertIsInstance(request.app.state.rate_limiter, TokenBucketLimiter)

    def test_home_renders_server_side_html_and_static_assets(self):
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                "os.environ", {"CHECKPOINT_DB_PATH": f"{directory}/checkpoints.sqlite"}
            ),
            TestClient(app) as client,
        ):
            page = client.get("/")
            css = client.get("/static/app.css")
            health = client.get("/health")

        self.assertEqual(page.status_code, 200)
        self.assertIn("Ask your data a question", page.text)
        self.assertEqual(css.status_code, 200)
        self.assertIn("background: #f4f7fb", css.text)
        self.assertEqual(health.json(), {"status": "ok"})

    def test_query_api_returns_clarification_interrupt_payload(self):
        result = WorkflowResponse(
            thread_id="thread-123",
            status="awaiting_clarification",
            user_input="Find the top customer",
            question="Rank by spending or order count?",
        )
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                "os.environ", {"CHECKPOINT_DB_PATH": f"{directory}/checkpoints.sqlite"}
            ),
            patch("api.routes.start_query", new=AsyncMock(return_value=result)),
            TestClient(app) as client,
        ):
            response = client.post(
                "/api/queries", json={"user_input": "Find the top customer"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "awaiting_clarification")
        self.assertEqual(
            response.json()["question"], "Rank by spending or order count?"
        )

    def test_html_clarification_form_is_server_rendered(self):
        result = WorkflowResponse(
            thread_id="thread-456",
            status="awaiting_clarification",
            user_input="Find the top customer",
            question="Rank by spending or order count?",
        )
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                "os.environ", {"CHECKPOINT_DB_PATH": f"{directory}/checkpoints.sqlite"}
            ),
            patch("api.routes.start_query", new=AsyncMock(return_value=result)),
            TestClient(app) as client,
        ):
            response = client.post(
                "/query", data={"user_input": "Find the top customer"}
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Rank by spending or order count?", response.text)
        self.assertIn("/threads/thread-456/clarification", response.text)

    def test_completed_page_offers_blank_new_question_form(self):
        result = WorkflowResponse(
            thread_id="thread-complete",
            status="completed",
            user_input="Old question",
            final_response="Old answer",
            sql_query="SELECT 1",
        )
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                "os.environ", {"CHECKPOINT_DB_PATH": f"{directory}/checkpoints.sqlite"}
            ),
            patch("api.routes.start_query", new=AsyncMock(return_value=result)),
            TestClient(app) as client,
        ):
            response = client.post("/query", data={"user_input": "Old question"})

        self.assertEqual(response.status_code, 200)
        self.assertIn('href="/">Ask another question</a>', response.text)
        self.assertNotIn('name="user_input"', response.text)

    def test_api_returns_429_and_retry_after_when_bucket_is_empty(self):
        app.state.rate_limiter = TokenBucketLimiter(capacity=1, refill_rate=1 / 60)
        result = WorkflowResponse(
            thread_id="thread-rate-limit",
            status="awaiting_clarification",
            user_input="Find the top customer",
            question="Which metric?",
        )
        with (
            TemporaryDirectory() as directory,
            patch.dict(
                "os.environ", {"CHECKPOINT_DB_PATH": f"{directory}/checkpoints.sqlite"}
            ),
            patch("api.routes.start_query", new=AsyncMock(return_value=result)) as start,
            TestClient(app) as client,
        ):
            first = client.post("/api/queries", json={"user_input": "First question"})
            second = client.post("/api/queries", json={"user_input": "Second question"})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.headers["retry-after"], "60")
        self.assertIn("Too many requests", second.json()["detail"])
        start.assert_awaited_once()

    def test_clarification_resumes_across_app_restarts(self):
        schema_llm = structured_llm(
            SchemaUnderstanding(
                intent="find top customer",
                relevant_tables=["users", "orders"],
                is_ambiguous=True,
                clarification_question="Rank by spending or orders?",
            ),
            SchemaUnderstanding(
                intent="find top customer by spending",
                relevant_tables=["users", "orders"],
                is_ambiguous=False,
            ),
        )
        ambiguity_llm = structured_llm(
            Clarification(
                is_ambiguous=True, clarification_question="Rank by spending or orders?"
            ),
            Clarification(is_ambiguous=False),
        )
        with TemporaryDirectory() as directory:
            checkpoint_path = f"{directory}/checkpoints.sqlite"
            with (
                patch.dict("os.environ", {"CHECKPOINT_DB_PATH": checkpoint_path}),
                patch.object(
                    schema_understanding, "schema_understanding_llm", schema_llm
                ),
                patch.object(clarification, "clarification_llm", ambiguity_llm),
                patch.object(
                    sql_generation,
                    "sql_generator_llm",
                    structured_llm(SQLGeneration(sql_query="SELECT id FROM users")),
                ),
                patch.object(
                    sql_review,
                    "sql_reviewer_llm",
                    structured_llm(SQLReview(is_valid=True, feedback="valid")),
                ),
                patch.object(
                    response_generation,
                    "response_generator_llm",
                    structured_llm(FinalResponse(response="Ada spent the most.")),
                ),
                patch.object(
                    sql_executor,
                    "execute_read_query",
                    new=AsyncMock(return_value=[{"name": "Ada"}]),
                ),
            ):
                with TestClient(app) as first_client:
                    paused = first_client.post(
                        "/api/queries", json={"user_input": "Find the top customer"}
                    ).json()
                self.assertEqual(paused["status"], "awaiting_clarification")

                # A fresh app/checkpointer instance proves the paused thread was persisted.
                with TestClient(app) as second_client:
                    completed = second_client.post(
                        f"/api/threads/{paused['thread_id']}/clarification",
                        json={"answer": "By spending"},
                    )

        self.assertEqual(completed.status_code, 200)
        self.assertEqual(completed.json()["status"], "completed")
        self.assertEqual(completed.json()["final_response"], "Ada spent the most.")
