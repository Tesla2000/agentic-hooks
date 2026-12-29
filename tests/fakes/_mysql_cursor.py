from collections.abc import Sequence
from typing import Self

from aiomysql import ProgrammingError

from tests.fakes._mysql_store import MysqlStore


class MysqlCursor:
    def __init__(self, database: MysqlStore) -> None:
        self._database = database
        self._row: tuple[str] | None = None
        self._found: list[tuple[str, str]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, sql: str, params: Sequence[str] = ()) -> None:
        self._database.executed.append((sql, params))
        if self._database.fail_on in sql:
            raise ProgrammingError(1064, "bad sql")
        if sql.startswith("SELECT"):
            value = self._database.rows.get(params[0])
            self._row = None if value is None else (value,)
        if sql.startswith("INSERT"):
            self._database.events.append(params)
            self._database.rows[params[0]] = params[1]

    async def fetchone(self) -> tuple[str] | None:
        return self._row
