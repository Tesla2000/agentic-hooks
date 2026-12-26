from typing import Protocol


class MysqlStore(Protocol):
    """What a fake MySQL cursor and connection need from the database behind them."""

    rows: dict[str, str]
    events: list[tuple[str, ...]]
    executed: list[tuple[str, tuple[str, ...]]]
    fail_on: str
    closed: int
