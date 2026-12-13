import psycopg
import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.cache.postgres import PostgresCache
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import PostgresDatabase

_FILE = SourceFile(label="a.py", source="x = 1\n")
_URL = "postgresql://db.invalid/verdicts"


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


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
    assert await cache.get(_FILE) is None
    assert await cache.put(_FILE, _Value(text="v")) is None
    assert await cache.get(_FILE) == _Value(text="v")
    assert set(database.urls) == {_URL}
    assert database.closed == len(database.urls)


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
    await cache.get(_FILE)
    assert database.urls == ["postgresql://other.invalid/x"]


@pytest.mark.parametrize("refusal", [psycopg.OperationalError, OSError])
async def test_an_unreachable_server_is_a_failure_without_the_url(
    database: PostgresDatabase, refusal: type[Exception]
) -> None:
    database.refuse = refusal(f"cannot reach {_URL}")
    expected = CacheFailure(reason=f"PostgreSQL {refusal.__name__}")
    assert await _cache().get(_FILE) == expected
    assert await _cache().put(_FILE, _Value(text="v")) == expected


@pytest.mark.parametrize("statement", ["CREATE", "SELECT", "INSERT"])
async def test_a_failing_statement_is_a_failure(
    database: PostgresDatabase, statement: str
) -> None:
    database.fail_on = statement
    cache = _cache()
    results = (await cache.get(_FILE), await cache.put(_FILE, _Value(text="v")))
    assert CacheFailure(reason="PostgreSQL ProgrammingError") in results


async def test_losing_the_race_to_create_the_table_is_not_a_failure(
    database: PostgresDatabase,
) -> None:
    database.fail_on, database.error = "CREATE", psycopg.errors.UniqueViolation
    assert await _cache().put(_FILE, _Value(text="v")) is None


async def test_every_write_adds_an_event_and_the_latest_wins(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", "/project")
    cache = _cache()
    await cache.put(SourceFile(label="a.py", source="x = 1  # old\n"), _Value(text="a"))
    await cache.put(SourceFile(label="b.py", source="x=1\n"), _Value(text="b"))
    assert [row[2:5] for row in database.rows] == [
        ("x = 1", "a.py", "/project"),
        ("x = 1", "b.py", "/project"),
    ]
    assert await cache.get(_FILE) == _Value(text="b")
    other = PostgresCache(model_provider=_Provider(), namespace="other")
    assert await other.get(_FILE) is None
