"""Small DBML parser for the schema shipped with this application."""

import re
from pathlib import Path

DEFAULT_SCHEMA_PATH = Path(__file__).with_name("db_reference.dbml")
_TABLE_PATTERN = re.compile(r"Table\s+(\w+)\s*\{(.*?)\}", re.DOTALL)
_COLUMN_PATTERN = re.compile(r"(\w+)\s+([\w(),]+)(?:\s+\[(.*?)\])?")
_RELATIONSHIP_PATTERN = re.compile(r"Ref:\s*(.+)")


def load_schema(path: Path = DEFAULT_SCHEMA_PATH) -> dict:
    """Parse DBML into table metadata and relationship declarations."""
    dbml = path.read_text(encoding="utf-8")
    tables: dict[str, dict] = {}

    for table_name, table_body in _TABLE_PATTERN.findall(dbml):
        columns: dict[str, dict[str, str | None]] = {}
        for line in table_body.splitlines():
            line = line.strip()
            if not line or line.startswith("Note:"):
                continue
            match = _COLUMN_PATTERN.fullmatch(line)
            if match:
                column_name, column_type, constraints = match.groups()
                columns[column_name] = {
                    "type": column_type,
                    "constraints": constraints,
                }
        tables[table_name] = columns

    relationships = [
        match.group(1).strip()
        for line in dbml.splitlines()
        if (match := _RELATIONSHIP_PATTERN.fullmatch(line.strip()))
    ]
    if not tables:
        raise ValueError(f"No tables were found in schema file: {path}")
    return {"tables": tables, "relationships": relationships}


# Parse the bundled schema once at startup so every conversation shares the same metadata.
SCHEMA = load_schema()
