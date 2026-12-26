from tests.fakes._mysql_connection import MysqlConnection


class MysqlDatabase:
    """A table of key to value that stands in for a MySQL server."""

    def __init__(self) -> None:
        self.rows: dict[str, str] = {}
        self.events: list[tuple[str, ...]] = []
        self.executed: list[tuple[str, tuple[str, ...]]] = []
        self.connects: list[dict[str, object]] = []
        self.closed = 0
        self.fail_on = "\0"
        self.refuse: Exception | None = None

    async def connect(self, **settings: object) -> MysqlConnection:
        self.connects.append(settings)
        if self.refuse is not None:
            raise self.refuse
        return MysqlConnection(self)
