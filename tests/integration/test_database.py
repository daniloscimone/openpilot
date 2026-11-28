import sqlite3

import pytest

from openpilot.database import DatabasePlayground, SQLiteReader
from openpilot.service import Service


def test_database_read_only_is_enforced_by_engine(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path / "private"))
    file = tmp_path / "engineering.sqlite"
    with sqlite3.connect(file) as connection:
        connection.executescript("CREATE TABLE parts(id INTEGER PRIMARY KEY, label TEXT, api_key TEXT);"
                                 "INSERT INTO parts VALUES (3, 'plate', 'fixture-value');")
    reader = SQLiteReader(file)
    assert reader.schema()["tables"][0]["columns"][0]["primary_key"] == 1
    assert reader.query("SELECT label FROM parts")["rows"] == [["plate"]]
    assert "SEARCH" in str(reader.query("SELECT label FROM parts WHERE id=3", explain=True))
    for statement in ("UPDATE parts SET label='changed'", "ATTACH DATABASE ':memory:' AS extra",
                      "PRAGMA query_only=OFF", "SELECT load_extension('forbidden')",
                      "WITH v AS (SELECT 1) DELETE FROM parts", "SELECT api_key AS label FROM parts",
                      "SELECT sql FROM sqlite_schema"):
        with pytest.raises((PermissionError, RuntimeError)):
            reader.query(statement)
    assert reader.query("SELECT label FROM parts")["rows"] == [["plate"]]


async def test_database_playground_uses_real_tables(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    service = Service(lambda *_: None)
    try:
        status = await service.call("database.playground", {})
        assert status["read_only"]
        rows = await service.call("database.query", {"sql": "SELECT count(*) FROM samples"})
        assert rows["rows"] == [[3]]
        snapshot = await service.call("context.get", {})
        assert "database" in snapshot["sources"]
        assert "samples" in [table["name"] for table in snapshot["database"]["tables"]]
    finally:
        await service.close()
    assert service.playground is not None and not service.playground.file.exists()


def test_playground_limits_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    playground = DatabasePlayground()
    try:
        view = playground.reader.query("SELECT id FROM samples ORDER BY id", limit=1)
        assert view["rows"] == [[1]] and view["truncated"]
    finally:
        playground.close()
