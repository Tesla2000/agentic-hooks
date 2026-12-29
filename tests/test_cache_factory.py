from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from agentic_hooks.classifier.cache import _cache_type
from agentic_hooks.classifier.cache._cache_type import CacheType
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.cache.mysql import MysqlCache
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import FactoryConfig


class _Value(BaseModel):
    text: str


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


def _create(config: FactoryConfig) -> BaseModel:
    return CacheFactory().create_cache(
        {
            **config.model_dump(exclude_none=True),
            "model_provider": _Provider(),
            "namespace": "q",
        }
    )


def _without(monkeypatch: pytest.MonkeyPatch, package: str) -> None:
    """Makes ``package`` look like it is not installed."""
    monkeypatch.setattr(
        _cache_type, "find_spec", lambda name: None if name == package else object()
    )


def test_a_sqlite_cache_takes_its_arguments_from_the_config(tmp_path: Path) -> None:
    config = FactoryConfig(
        type="sqlite", connector={"path": str(tmp_path / "c.sqlite3")}
    )
    cache = _create(config)
    assert isinstance(cache, SqliteCache)
    assert cache.namespace == "q"
    assert cache.connector.path == tmp_path / "c.sqlite3"


def test_a_sqlite_cache_needs_no_arguments() -> None:
    assert isinstance(_create(FactoryConfig(type="sqlite")), SqliteCache)


def test_a_mysql_cache_takes_its_arguments_from_the_config() -> None:
    config = FactoryConfig(
        type="mysql",
        connector={"host": "db.example", "port": 3307, "database": "cache"},
    )
    cache = _create(config)
    assert isinstance(cache, MysqlCache)
    assert cache.namespace == "q"
    assert (cache.connector.host, cache.connector.port, cache.connector.database) == (
        "db.example",
        3307,
        "cache",
    )


def test_a_mysql_cache_without_arguments_reads_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MYSQL_HOST", "env-host")
    cache = _create(FactoryConfig(type="mysql"))
    assert isinstance(cache, MysqlCache)
    assert cache.connector.host == "env-host"


def test_arguments_win_over_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "env-host")
    monkeypatch.setenv("MYSQL_PORT", "3308")
    config = FactoryConfig(type="mysql", connector={"host": "arg-host"})
    cache = _create(config)
    assert isinstance(cache, MysqlCache)
    assert (cache.connector.host, cache.connector.port) == ("arg-host", 3308)


def test_a_config_without_a_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="type is required"):
        _create(FactoryConfig())


def test_an_unknown_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="redis"):
        _create(FactoryConfig(type="redis"))


def test_an_argument_the_cache_does_not_have_is_rejected() -> None:
    with pytest.raises(ValidationError, match="hots"):
        _create(FactoryConfig(type="sqlite", hots="x"))


def test_every_installed_cache_is_available() -> None:
    assert CacheType.list_installed() == (
        CacheType.SQLITE,
        CacheType.MYSQL,
        CacheType.POSTGRES,
    )


def test_a_cache_whose_package_is_missing_is_not_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "aiomysql")
    assert CacheType.list_installed() == (CacheType.SQLITE, CacheType.POSTGRES)


def test_asking_for_a_cache_whose_package_is_missing_lists_what_can_be_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "aiomysql")
    with pytest.raises(ValueError, match="mysql needs the aiomysql package.*sqlite"):
        _create(FactoryConfig(type="mysql"))


def test_a_missing_package_does_not_stop_the_other_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without(monkeypatch, "aiomysql")
    assert isinstance(_create(FactoryConfig(type="sqlite")), SqliteCache)


def test_the_factory_is_generic_around_the_model_type() -> None:
    cache = CacheFactory[_Value]().create_cache(
        {"type": "sqlite", "model_provider": _Provider(), "namespace": "q"}
    )
    assert isinstance(cache, SqliteCache)
