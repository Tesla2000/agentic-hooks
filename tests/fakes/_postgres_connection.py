from typing import Self

from tests.fakes._postgres_cursor import PostgresCursor
from tests.fakes._postgres_store import PostgresStore


class PostgresConnection:
    def __init__(self, database: PostgresStore) -> None:
        self._database = database

    def cursor(self) -> PostgresCursor:
        return PostgresCursor(self._database)

    async def close(self) -> None:
        self._database.closed += 1

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()
