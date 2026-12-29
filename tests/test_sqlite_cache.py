import json
import sqlite3
from contextlib import closing
from pathlib import Path

import aiosqlite
import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.classifier.cache.sqlite._cache_connector import CacheConnector
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import read_one

_FILE = SourceFile(label="a.py", source="x = 1\n")


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


def _cache(tmp_path: Path, namespace: str = "q") -> SqliteCache[_Value]:
    return SqliteCache(
        model_provider=_Provider(),
        namespace=namespace,
        connector=CacheConnector(path=tmp_path / "c.sqlite3"),
    )


async def test_a_value_is_read_back(tmp_path: Path) -> None:
    cache = _cache(tmp_path)
    assert await cache.put(_FILE, _Value(text="v")) is None
    assert await read_one(cache, _FILE) == _Value(text="v")


async def test_an_unknown_file_is_a_miss(tmp_path: Path) -> None:
    assert await read_one(_cache(tmp_path), _FILE) is None


async def test_the_latest_event_wins_and_no_event_is_replaced(tmp_path: Path) -> None:
    cache = _cache(tmp_path)
    await cache.put(_FILE, _Value(text="old"))
    await cache.put(_FILE, _Value(text="new"))
    assert await read_one(cache, _FILE) == _Value(text="new")
    with closing(sqlite3.connect(tmp_path / "c.sqlite3")) as connection:
        rows = connection.execute("SELECT value FROM verdict_events ORDER BY id")
        assert [json.loads(row[0]) for row in rows] == [
            {"text": "old"},
            {"text": "new"},
        ]


async def test_formatting_does_not_change_the_key(tmp_path: Path) -> None:
    cache = _cache(tmp_path)
    await cache.put(_FILE, _Value(text="v"))
    assert await read_one(
        cache, SourceFile(label="b.py", source="x   =   1  # note\n")
    ) == _Value(text="v")


async def test_questions_do_not_share_values(tmp_path: Path) -> None:
    await _cache(tmp_path, "one").put(_FILE, _Value(text="v"))
    assert await read_one(_cache(tmp_path, "two"), _FILE) is None


async def test_the_connector_creates_missing_directories(tmp_path: Path) -> None:
    connector = CacheConnector(path=tmp_path / "deep" / "dir" / "c.sqlite3")
    connection = await connector.connect()
    assert isinstance(connection, aiosqlite.Connection)
    await connection.close()
    assert connector.path.is_file()


def test_the_default_path_is_under_the_project(tmp_path: Path) -> None:
    expected = tmp_path.resolve() / ".claude" / "cache" / "dto_checks.sqlite3"
    assert CacheConnector().path == expected


def test_the_default_path_falls_back_to_the_working_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")
    assert CacheConnector().path == (
        Path.cwd().resolve() / ".claude" / "cache" / "dto_checks.sqlite3"
    )


async def test_a_database_that_cannot_open_is_a_failure_not_an_exception(
    tmp_path: Path,
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("")
    cache = SqliteCache(
        model_provider=_Provider(),
        namespace="q",
        connector=CacheConnector(path=blocker / "c.sqlite3"),
    )
    assert isinstance(await read_one(cache, _FILE), CacheFailure)
    assert isinstance(await cache.put(_FILE, _Value(text="v")), CacheFailure)


async def test_a_database_that_is_not_sqlite_is_a_failure(tmp_path: Path) -> None:
    path = tmp_path / "c.sqlite3"
    path.write_text("this is not a database" * 100)
    cache = SqliteCache(
        model_provider=_Provider(), namespace="q", connector=CacheConnector(path=path)
    )
    assert isinstance(await read_one(cache, _FILE), CacheFailure)
    assert isinstance(await cache.put(_FILE, _Value(text="v")), CacheFailure)


async def test_a_query_that_fails_is_a_failure(tmp_path: Path) -> None:
    connector = CacheConnector(
        path=tmp_path / "c.sqlite3",
        schema_sql="CREATE TABLE IF NOT EXISTS other (key TEXT);",
    )
    cache = SqliteCache(model_provider=_Provider(), namespace="q", connector=connector)
    read = await read_one(cache, _FILE)
    write = await cache.put(_FILE, _Value(text="v"))
    assert isinstance(read, CacheFailure)
    assert "no such table" in read.reason
    assert isinstance(write, CacheFailure)
