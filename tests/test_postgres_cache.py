from pathlib import Path
from unittest.mock import patch

import psycopg
import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.cache.postgres import PostgresCache
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import PostgresDatabase, read_one

_FILE = SourceFile(label="a.py", source="x = 1\n")
_URL = "postgresql://db.invalid/verdicts"


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


class _Number(BaseModel):
    number: int


class _NumberProvider(ModelProvider[_Number]):
    def get_model(self) -> type[_Number]:
        return _Number


@pytest.fixture
def database(
    postgres_database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch
) -> PostgresDatabase:
    monkeypatch.setenv("POSTGRES_URL", _URL)
    return postgres_database


def _cache() -> PostgresCache:
    return PostgresCache(model_provider=_Provider(), namespace="q")


async def test_a_value_is_read_back(database: PostgresDatabase) -> None:
    cache = _cache()
    assert await read_one(cache, _FILE) is None
    assert await cache.put(_FILE, _Value(text="v")) is None
    assert await read_one(cache, _FILE) == _Value(text="v")
    assert set(database.urls) == {_URL}
    assert database.closed == len(database.urls)


async def test_a_stored_value_that_does_not_fit_the_model_is_a_miss(
    database: PostgresDatabase,
) -> None:
    await _cache().put(_FILE, _Value(text="v"))
    other = PostgresCache(model_provider=_NumberProvider(), namespace="q")
    assert await other.get_all((_FILE,)) == (None,)


async def test_connector_arguments_override_the_environment(
    database: PostgresDatabase,
) -> None:
    cache = CacheFactory[_Value]().create_cache(
        {
            "type": "postgres",
            "connector": {"url": "postgresql://other.invalid/x"},
            "model_provider": _Provider(),
            "namespace": "q",
        }
    )
    await read_one(cache, _FILE)
    assert database.urls == ["postgresql://other.invalid/x"]


@pytest.mark.parametrize("refusal", [psycopg.OperationalError, OSError])
async def test_an_unreachable_server_is_a_failure_without_the_url(
    database: PostgresDatabase, refusal: type[Exception]
) -> None:
    database.refuse = refusal(f"cannot reach {_URL}")
    expected = CacheFailure(reason=f"PostgreSQL {refusal.__name__}")
    assert await read_one(_cache(), _FILE) == expected
    assert await _cache().put(_FILE, _Value(text="v")) == expected


@pytest.mark.parametrize("statement", ["CREATE", "SELECT", "INSERT"])
async def test_a_failing_statement_is_a_failure(
    database: PostgresDatabase, statement: str
) -> None:
    database.fail_on = statement
    cache = _cache()
    results = (await read_one(cache, _FILE), await cache.put(_FILE, _Value(text="v")))
    assert CacheFailure(reason="PostgreSQL ProgrammingError") in results


async def test_losing_the_race_to_create_the_table_is_not_a_failure(
    database: PostgresDatabase,
) -> None:
    database.fail_on, database.error = "CREATE", psycopg.errors.UniqueViolation
    assert await _cache().put(_FILE, _Value(text="v")) is None


async def test_every_write_adds_an_event_and_the_latest_wins(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    project = str(tmp_path / "project")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", project)
    cache = _cache()
    await cache.put(SourceFile(label="a.py", source="x = 1  # old\n"), _Value(text="a"))
    await cache.put(SourceFile(label="b.py", source="x=1\n"), _Value(text="b"))
    assert [row[2:5] for row in database.rows] == [
        ("x = 1", "a.py", project),
        ("x = 1", "b.py", project),
    ]
    assert await read_one(cache, _FILE) == _Value(text="b")
    other = PostgresCache(model_provider=_Provider(), namespace="other")
    assert await read_one(other, _FILE) is None


async def test_an_invalidated_value_is_hidden_and_keeps_its_events(
    database: PostgresDatabase,
) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="v"))
    assert await cache.put(_FILE, None) is None
    assert await read_one(cache, _FILE) is None
    assert len(database.rows) == 2


async def test_many_files_are_read_over_one_connection(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = _cache()
    other = SourceFile(label="b.py", source="y = 2\n")
    absent = SourceFile(label="c.py", source="z = 3\n")
    await cache.put(_FILE, _Value(text="old"))
    await cache.put(other, _Value(text="b"))
    await cache.put(_FILE, _Value(text="new"))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "elsewhere"))
    before = len(database.urls)
    values = await _cache().get_all((_FILE, absent, other))
    assert values == (_Value(text="new"), None, _Value(text="b"))
    assert len(database.urls) == before + 1
    assert database.closed == len(database.urls)


async def test_many_files_from_an_unreachable_server_are_a_failure(
    database: PostgresDatabase,
) -> None:
    database.refuse = OSError(f"cannot reach {_URL}")
    expected = CacheFailure(reason="PostgreSQL OSError")
    other = SourceFile(label="b.py", source="y = 2\n")
    assert await _cache().get_all((_FILE, other)) == expected


async def test_a_failing_read_of_many_files_is_a_failure(
    database: PostgresDatabase,
) -> None:
    database.fail_on = "SELECT"
    expected = CacheFailure(reason="PostgreSQL ProgrammingError")
    other = SourceFile(label="b.py", source="y = 2\n")
    assert await _cache().get_all((_FILE, other)) == expected


async def test_what_was_read_or_written_needs_no_connection_again(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    other = SourceFile(label="b.py", source="y = 2\n")
    await _cache().put(_FILE, _Value(text="a"))
    await _cache().put(other, _Value(text="b"))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "elsewhere"))
    cache = _cache()
    assert await read_one(cache, _FILE) == _Value(text="a")
    assert await cache.get_all((other,)) == (_Value(text="b"),)
    database.refuse = OSError("down")
    assert await read_one(cache, _FILE) == _Value(text="a")
    values = await cache.get_all((other, _FILE))
    assert values == (_Value(text="b"), _Value(text="a"))


async def test_a_change_made_elsewhere_is_seen_once_the_copy_is_deleted(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="old"))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "elsewhere"))
    await _cache().put(_FILE, _Value(text="new"))
    assert await read_one(cache, _FILE) == _Value(text="old")
    cache.local_copy.connector.path.unlink()
    assert await read_one(cache, _FILE) == _Value(text="new")


async def test_a_local_copy_that_cannot_be_opened_is_a_failure(
    database: PostgresDatabase,
) -> None:
    cache = _cache()
    cache.local_copy.connector.path.mkdir(parents=True)
    assert isinstance(await read_one(cache, _FILE), CacheFailure)
    assert isinstance(await cache.get_all((_FILE,)), CacheFailure)
    assert isinstance(await cache.put(_FILE, _Value(text="v")), CacheFailure)


async def test_a_value_that_cannot_be_copied_is_a_failure(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    await _cache().put(_FILE, _Value(text="v"))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "elsewhere"))
    failure = CacheFailure(reason="disk full")
    with patch.object(
        SqliteCache, SqliteCache.put.__name__, autospec=True, return_value=failure
    ):
        assert await read_one(_cache(), _FILE) == failure
        assert await _cache().get_all((_FILE,)) == failure
