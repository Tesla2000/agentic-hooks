from typing import Protocol


class PostgresStore(Protocol):
    """What a fake PostgreSQL cursor and connection need from the database behind them."""

    rows: list[tuple[str, ...]]
    error: type[Exception]
    fail_on: str
    closed: int

    def find_latest(self, check: str, key: str) -> str | None: ...
