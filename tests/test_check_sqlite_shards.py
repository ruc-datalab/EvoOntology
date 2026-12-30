import json
import sqlite3
import sys
from contextlib import closing

import pytest

from scripts.check_sqlite_shards import differences, main, table_shapes


def database(path, sql):
    with closing(sqlite3.connect(path)) as db:
        db.executescript(sql)
    return path


def test_only_shapes_matter_and_files_stay_unchanged(tmp_path):
    sql = """CREATE TABLE "client's orders" (id INTEGER PRIMARY KEY, notes TEXT);"""
    a = database(tmp_path / "a #1.db", sql)
    b = database(
        tmp_path / "b?2.db", sql + """INSERT INTO "client's orders" VALUES(1,'private');"""
    )
    before = b.read_bytes()
    assert not any(differences(table_shapes(a), table_shapes(b)).values())
    assert b.read_bytes() == before


@pytest.mark.parametrize(
    "columns",
    ["b INT,a TEXT", "a TEXT,b TEXT", "a TEXT,b INT NOT NULL", "a TEXT,b INT PRIMARY KEY"],
)
def test_reports_column_drift(tmp_path, columns):
    a = database(tmp_path / "a.db", "CREATE TABLE orders(a TEXT,b INT)")
    b = database(tmp_path / "b.db", f"CREATE TABLE orders({columns})")
    assert differences(table_shapes(a), table_shapes(b))["changed"] == ["orders"]


def test_missing_file_is_not_created(tmp_path):
    path = tmp_path / "typo.db"
    with pytest.raises(sqlite3.OperationalError):
        table_shapes(path)
    assert not path.exists()


def test_empty_database_is_not_a_valid_reference(tmp_path):
    with pytest.raises(ValueError):
        table_shapes(database(tmp_path / "empty.db", ""))


def test_cli_checks_all_shards_and_returns_nonzero_on_drift(tmp_path, monkeypatch, capsys):
    a = database(tmp_path / "a.db", "CREATE TABLE x(id INT)")
    b = database(tmp_path / "b.db", "CREATE TABLE y(id INT)")
    monkeypatch.setattr(sys, "argv", ["check", str(a), str(b), str(a)])
    assert main() == 1
    first, second = map(json.loads, capsys.readouterr().out.splitlines())
    assert first["missing"] == ["x"] and first["extra"] == ["y"]
    assert second["missing"] == second["extra"] == []
