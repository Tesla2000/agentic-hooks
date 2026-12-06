import psycopg
import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.cache._cache_type import CacheType
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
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


def test_a_value_is_read_back(database: PostgresDatabase) -> None:
    cache = _cache()
    assert cache.get(_FILE) is None
    assert cache.put(_FILE, _Value(text="v")) is None
    assert cache.get(_FILE) == _Value(text="v")
    assert set(database.urls) == {_URL}
    assert database.closed == len(database.urls)


def test_connector_arguments_override_the_environment(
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
    cache.get(_FILE)
    assert database.urls == ["postgresql://other.invalid/x"]


@pytest.mark.parametrize("refusal", [psycopg.OperationalError, OSError])
def test_an_unreachable_server_is_a_failure_without_the_url(
    database: PostgresDatabase, refusal: type[Exception]
) -> None:
    database.refuse = refusal(f"cannot reach {_URL}")
    expected = CacheFailure(reason=f"PostgreSQL {refusal.__name__}")
    assert _cache().get(_FILE) == expected
    assert _cache().put(_FILE, _Value(text="v")) == expected


@pytest.mark.parametrize("statement", ["CREATE", "SELECT", "INSERT"])
def test_a_failing_statement_is_a_failure(
    database: PostgresDatabase, statement: str
) -> None:
    database.fail_on = statement
    cache = _cache()
    results = (cache.get(_FILE), cache.put(_FILE, _Value(text="v")))
    assert CacheFailure(reason="PostgreSQL ProgrammingError") in results


@pytest.mark.parametrize(
    ("url", "expected"),
    [(None, CacheType.SQLITE), ("", CacheType.SQLITE), (_URL, CacheType.POSTGRES)],
)
def test_the_default_follows_the_url(
    monkeypatch: pytest.MonkeyPatch, url: str | None, expected: CacheType
) -> None:
    if url is not None:
        monkeypatch.setenv("POSTGRES_URL", url)
    assert DefaultCacheType().cache_type is expected


def test_losing_the_race_to_create_the_table_is_not_a_failure(
    database: PostgresDatabase,
) -> None:
    database.fail_on, database.error = "CREATE", psycopg.errors.UniqueViolation
    assert _cache().put(_FILE, _Value(text="v")) is None


def test_many_values_share_one_connection(database: PostgresDatabase) -> None:
    cache = _cache()
    other = SourceFile(label="b.py", source="y = 2\n")
    values = (_Value(text="a"), _Value(text="b"))
    assert cache.put_many((_FILE, other), values) is None
    assert cache.get_many((_FILE, other)) == values
    assert len(database.urls) == 2


@pytest.mark.parametrize("statement", ["SELECT", "INSERT"])
def test_a_failing_bulk_statement_is_a_failure(
    database: PostgresDatabase, statement: str
) -> None:
    database.fail_on = statement
    cache = _cache()
    results = (
        cache.get_many((_FILE,)),
        cache.put_many((_FILE,), (_Value(text="v"),)),
    )
    assert CacheFailure(reason="PostgreSQL ProgrammingError") in results


def test_bulk_access_to_an_unreachable_server_is_a_failure(
    database: PostgresDatabase,
) -> None:
    database.refuse = OSError("down")
    expected = CacheFailure(reason="PostgreSQL OSError")
    assert _cache().get_many((_FILE,)) == expected
    assert _cache().put_many((_FILE,), (_Value(text="v"),)) == expected


def test_every_write_adds_an_event_and_the_latest_wins(
    database: PostgresDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", "/project")
    cache = _cache()
    cache.put(SourceFile(label="a.py", source="x = 1  # old\n"), _Value(text="a"))
    cache.put(SourceFile(label="b.py", source="x=1\n"), _Value(text="b"))
    assert [row[2:5] for row in database.rows] == [
        ("x = 1", "a.py", "/project"),
        ("x = 1", "b.py", "/project"),
    ]
    assert cache.get(_FILE) == _Value(text="b")
    other = PostgresCache(model_provider=_Provider(), namespace="other")
    assert other.get(_FILE) is None
