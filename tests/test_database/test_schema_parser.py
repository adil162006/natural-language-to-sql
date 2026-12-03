"""Tests for the bundled DBML schema parser."""

from unittest import TestCase

from database.schema_parser import SCHEMA, load_schema


class SchemaParserTests(TestCase):
    def test_bundled_schema_has_tables_and_relationships(self):
        self.assertIn("users", SCHEMA["tables"])
        self.assertIn("id", SCHEMA["tables"]["users"])
        self.assertTrue(
            any("orders.user_id" in relation for relation in SCHEMA["relationships"])
        )

    def test_missing_schema_path_raises_helpful_error(self):
        from pathlib import Path

        with self.assertRaises(FileNotFoundError):
            load_schema(Path("does-not-exist.dbml"))
