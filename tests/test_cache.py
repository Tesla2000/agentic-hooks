import sqlite3
from pathlib import Path

from cache_connector import CacheConnector
from cache_key import CacheKey
from cache_table import CacheTable
from check_cache import CheckCache


class TestCacheConnector:
    @staticmethod
    def test_connect_creates_database_and_schema(tmp_path: Path) -> None:
        connection = CacheConnector.connect(tmp_path / "nested" / "c.sqlite3")
        assert isinstance(connection, sqlite3.Connection)
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE name = 'checks'"
        ).fetchall()
        assert tables == [("checks",)]

    @staticmethod
    def test_unwritable_location_is_returned_as_value(tmp_path: Path) -> None:
        blocker = tmp_path / "file"
        blocker.write_text("")
        assert isinstance(
            CacheConnector.connect(blocker / "c.sqlite3"), OSError
        )


class TestCheckCache:
    @staticmethod
    def test_put_then_get_returns_value(tmp_path: Path) -> None:
        connection = CacheConnector.connect(tmp_path / "c.sqlite3")
        assert isinstance(connection, sqlite3.Connection)
        cache = CheckCache(connection=connection)
        key = CacheKey(CacheTable.classifications, "abc")
        cache.put(key, "data")
        assert cache.get(key) == "data"

    @staticmethod
    def test_missing_key_is_none(tmp_path: Path) -> None:
        connection = CacheConnector.connect(tmp_path / "c.sqlite3")
        assert isinstance(connection, sqlite3.Connection)
        cache = CheckCache(connection=connection)
        assert cache.get(CacheKey(CacheTable.clean_sources, "x")) is None

    @staticmethod
    def test_no_connection_means_no_cache() -> None:
        cache = CheckCache(connection=None)
        key = CacheKey(CacheTable.classifications, "abc")
        cache.put(key, "data")
        assert cache.get(key) is None

    @staticmethod
    def test_database_errors_are_swallowed(tmp_path: Path) -> None:
        connection = CacheConnector.connect(tmp_path / "c.sqlite3")
        assert isinstance(connection, sqlite3.Connection)
        connection.close()
        cache = CheckCache(connection=connection)
        key = CacheKey(CacheTable.classifications, "abc")
        cache.put(key, "data")
        assert cache.get(key) is None
