from typing import Self

from tests.fakes._mysql_cursor import MysqlCursor
from tests.fakes._mysql_store import MysqlStore


class MysqlConnection:
    def __init__(self, database: MysqlStore) -> None:
        self._database = database

    def cursor(self) -> MysqlCursor:
        return MysqlCursor(self._database)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        self._database.closed += 1

    def close(self) -> None:
        self._database.closed += 1
