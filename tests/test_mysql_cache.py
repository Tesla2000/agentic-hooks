import pytest
from aiomysql import OperationalError
from pydantic import BaseModel, SecretStr

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.cache.mysql import MysqlCache
from agentic_hooks.classifier.cache.mysql._mysql_connector import MysqlConnector
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import MysqlDatabase, read_one

_FILE = SourceFile(label="a.py", source="x = 1\n")


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


@pytest.fixture
def database(mysql_database: MysqlDatabase) -> MysqlDatabase:
    return mysql_database


def _cache(namespace: str = "q") -> MysqlCache:
    return MysqlCache(model_provider=_Provider(), namespace=namespace)


async def test_a_value_is_read_back(database: MysqlDatabase) -> None:
    cache = _cache()
    assert await cache.put(_FILE, _Value(text="v")) is None
    assert await read_one(cache, _FILE) == _Value(text="v")


async def test_an_unknown_file_is_a_miss(database: MysqlDatabase) -> None:
    assert await read_one(_cache(), _FILE) is None


async def test_putting_again_replaces_the_value(database: MysqlDatabase) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="old"))
    await cache.put(_FILE, _Value(text="new"))
    assert await read_one(cache, _FILE) == _Value(text="new")
    assert len(database.rows) == 1


async def test_formatting_does_not_change_the_key(database: MysqlDatabase) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="v"))
    assert await read_one(
        cache, SourceFile(label="b.py", source="x   =   1  # note\n")
    ) == _Value(text="v")


async def test_questions_do_not_share_values(database: MysqlDatabase) -> None:
    await _cache("one").put(_FILE, _Value(text="v"))
    assert await read_one(_cache("two"), _FILE) is None


async def test_the_key_is_a_fixed_width_hash_not_the_source(
    database: MysqlDatabase,
) -> None:
    await _cache().put(_FILE, _Value(text="v"))
    (key,) = database.rows
    assert len(key) == 64
    assert _FILE.source not in key


async def test_values_go_to_the_server_as_parameters_not_as_sql_text(
    database: MysqlDatabase,
) -> None:
    await _cache().put(_FILE, _Value(text="it's a value"))
    sql, params = database.executed[-1]
    assert "it's a value" not in sql
    assert params[1] == _Value(text="it's a value").model_dump_json()


async def test_the_table_is_created_on_every_connection(
    database: MysqlDatabase,
) -> None:
    await read_one(_cache(), _FILE)
    assert database.executed[0][0].startswith(
        "CREATE TABLE IF NOT EXISTS verdict_events"
    )


async def test_every_connection_is_closed(database: MysqlDatabase) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="v"))
    await read_one(cache, _FILE)
    assert database.closed == 2


async def test_a_server_that_cannot_be_reached_is_a_failure(
    database: MysqlDatabase,
) -> None:
    database.refuse = OperationalError(2003, "Can't connect")
    cache = _cache()
    assert await read_one(cache, _FILE) == CacheFailure(
        reason='(2003, "Can\'t connect")'
    )
    assert await cache.put(_FILE, _Value(text="v")) == CacheFailure(
        reason='(2003, "Can\'t connect")'
    )


async def test_a_failed_read_is_a_failure_and_the_connection_is_closed(
    database: MysqlDatabase,
) -> None:
    database.fail_on = "SELECT"
    assert await read_one(_cache(), _FILE) == CacheFailure(reason="(1064, 'bad sql')")
    assert database.closed == 1


async def test_a_failed_write_is_a_failure_and_the_connection_is_closed(
    database: MysqlDatabase,
) -> None:
    database.fail_on = "INSERT"
    assert await _cache().put(_FILE, _Value(text="v")) == CacheFailure(
        reason="(1064, 'bad sql')"
    )
    assert database.closed == 1


async def test_a_table_that_cannot_be_created_is_a_failure(
    database: MysqlDatabase,
) -> None:
    database.fail_on = "CREATE"
    assert await read_one(_cache(), _FILE) == CacheFailure(reason="(1064, 'bad sql')")
    assert database.closed == 1


async def test_a_network_error_is_a_failure(database: MysqlDatabase) -> None:
    database.refuse = TimeoutError("timed out")
    assert await read_one(_cache(), _FILE) == CacheFailure(reason="timed out")


async def test_the_connector_passes_its_settings_to_the_driver(
    database: MysqlDatabase,
) -> None:
    connector = MysqlConnector(
        host="db.example",
        port=3307,
        user="hooks",
        password=SecretStr("pw"),
        database="cache",
        connect_timeout=2,
    )
    await read_one(
        MysqlCache(model_provider=_Provider(), namespace="q", connector=connector),
        _FILE,
    )
    assert database.connects == [
        {
            "host": "db.example",
            "port": 3307,
            "user": "hooks",
            "password": "pw",  # pragma: allowlist secret
            "db": "cache",
            "connect_timeout": 2,
            "autocommit": True,
        }
    ]


def test_the_connector_reads_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MYSQL_HOST", "env-host")
    monkeypatch.setenv("MYSQL_PASSWORD", "env-pw")
    connector = MysqlConnector()
    assert connector.host == "env-host"
    assert connector.password.get_secret_value() == "env-pw"
    assert connector.port == 3306


def test_the_password_is_not_shown(database: MysqlDatabase) -> None:
    connector = MysqlConnector(password=SecretStr("pw"))
    assert "pw" not in repr(connector)


async def test_the_latest_event_wins_and_no_event_is_replaced(
    database: MysqlDatabase,
) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="old"))
    await cache.put(_FILE, _Value(text="new"))
    assert await read_one(cache, _FILE) == _Value(text="new")
    assert len(database.events) == 2


async def test_only_inserts_and_reads_are_sent_after_the_schema(
    database: MysqlDatabase,
) -> None:
    cache = _cache()
    await cache.put(_FILE, _Value(text="v"))
    await read_one(cache, _FILE)
    statements = {sql.split()[0] for sql, _ in database.executed}
    assert statements == {"CREATE", "INSERT", "SELECT"}
