from enum import Enum
from importlib.util import find_spec
from typing import Self


class CacheType(str, Enum):
    SQLITE = "sqlite"
    MYSQL = "mysql"
    POSTGRES = "postgres"

    @property
    def package(self) -> str:
        """The package this cache needs."""
        return _PACKAGES[self]

    @classmethod
    def list_installed(cls) -> tuple[Self, ...]:
        """The caches whose package is installed."""
        return tuple(type_ for type_ in cls if find_spec(type_.package) is not None)


_PACKAGES = {
    CacheType.SQLITE: "aiosqlite",
    CacheType.MYSQL: "aiomysql",
    CacheType.POSTGRES: "psycopg",
}
