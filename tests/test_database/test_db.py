"""Database URL and read-only execution tests."""

import threading
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from database import db


class DatabaseUrlTests(TestCase):
    def test_postgresql_urls_use_sync_psycopg_driver(self):
        with patch.dict(
            "os.environ",
            {"DATABASE_URL": "postgresql://test:test@localhost/example"},
        ):
            self.assertEqual(db._database_url().drivername, "postgresql+psycopg")

    def test_mysql_urls_use_pymysql_driver(self):
        with patch.dict(
            "os.environ",
            {"DATABASE_URL": "mysql://test:test@localhost/example"},
        ):
            self.assertEqual(db._database_url().drivername, "mysql+pymysql")

    def test_write_queries_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Only SELECT"):
            db._validate_read_query("DELETE FROM users")
        with self.assertRaisesRegex(ValueError, "Only one SQL statement"):
            db._validate_read_query("SELECT 1; SELECT 2")


class ReadQueryExecutionTests(IsolatedAsyncioTestCase):
    async def test_blocking_driver_runs_in_worker_thread(self):
        main_thread = threading.get_ident()

        class FakeConnection:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def execute(self, _query):
                self.execution_thread = threading.get_ident()
                return self

            def mappings(self):
                return self

            def all(self):
                return [{"count": 3}]

        connection = FakeConnection()

        class FakeEngine:
            def connect(self):
                return connection

        with patch.object(db, "get_engine", return_value=FakeEngine()):
            rows = await db.execute_read_query("SELECT count(*) FROM users")

        self.assertEqual(rows, [{"count": 3}])
        self.assertNotEqual(connection.execution_thread, main_thread)
