import psycopg

from tests.fakes._postgres_connection import PostgresConnection


class PostgresDatabase:
    """An event table that stands in for a PostgreSQL server."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, ...]] = []
        self.urls: list[str] = []
        self.error: type[Exception] = psycopg.ProgrammingError
        self.closed = 0
        self.fail_on = "\0"
        self.refuse: Exception | None = None

    def find_latest(self, check: str, key: str) -> str | None:
        return next((r[-1] for r in reversed(self.rows) if r[:2] == (check, key)), None)

    async def connect(self, url: str, **settings: object) -> PostgresConnection:
        self.urls.append(url)
        if self.refuse is not None:
            raise self.refuse
        return PostgresConnection(self)
