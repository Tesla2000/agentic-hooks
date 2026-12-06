import tempfile
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pymysql
import pytest

from tests.chat_server import ChatServer
from tests.fakes import MysqlDatabase, PostgresDatabase


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep hook state, caches and the project directory inside ``tmp_path``.

    Provider keys are removed, so no test can reach a real service by accident.
    """
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    return tmp_path


@pytest.fixture
def chat_server() -> Iterator[ChatServer]:
    server = ChatServer()
    server.start()
    yield server
    server.stop()


@pytest.fixture
def mysql_database(monkeypatch: pytest.MonkeyPatch) -> MysqlDatabase:
    """A table that stands in for any MySQL server a cache connects to."""
    database = MysqlDatabase()
    monkeypatch.setattr(pymysql, "connect", database.connect)
    return database


@pytest.fixture
def postgres_database(monkeypatch: pytest.MonkeyPatch) -> PostgresDatabase:
    """A table that stands in for any PostgreSQL server a cache connects to."""
    database = PostgresDatabase()
    monkeypatch.setattr(psycopg, "connect", database.connect)
    return database
