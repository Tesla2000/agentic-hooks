from typing import Self

from tests.fakes._postgres_store import PostgresStore


class PostgresCursor:
    def __init__(self, database: PostgresStore) -> None:
        self._database = database
        self._row: tuple[str] | None = None
        self._found: list[tuple[str, str]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, sql: str | bytes, params: tuple[str, ...] = ()) -> None:
        text = sql.decode() if isinstance(sql, bytes) else sql
        if self._database.fail_on in text:
            raise self._database.error("bad sql")
        if text.startswith("SELECT") and "ANY" not in text:
            found = self._database.find_latest(params[0], params[1])
            self._row = None if found is None else (found,)
        elif text.startswith("SELECT"):
            self._found = [
                (key, value)
                for key in params[1]
                if (value := self._database.find_latest(params[0], key)) is not None
            ]
        if text.startswith("INSERT"):
            self._database.rows.append(params)

    async def fetchone(self) -> tuple[str] | None:
        return self._row

    async def fetchall(self) -> list[tuple[str, str]]:
        return self._found

    async def executemany(self, sql: str, params: list[tuple[str, str]]) -> None:
        for item in params:
            await self.execute(sql, item)
