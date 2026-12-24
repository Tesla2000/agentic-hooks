import hashlib

import aiomysql
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer
from agentic_hooks.classifier.cache.mysql._mysql_connector import MysqlConnector

_SELECT = (
    "SELECT cache_value FROM verdict_events WHERE cache_key = %s "
    "ORDER BY id DESC LIMIT 1"
)
_INSERT = "INSERT INTO verdict_events (cache_key, cache_value) VALUES (%s, %s)"


class MysqlCache[Value: BaseModel](Cache[Value]):
    """Appends every stored value to a MySQL event log and reads the latest.

    Rows are never updated or deleted. A value is found by the key of the
    file's normalized source.

    ``namespace`` is set by whoever builds the cache. It must identify the
    question being asked, so two questions about the same file never share a
    value.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    namespace: str
    connector: MysqlConnector = Field(default_factory=MysqlConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)

    @field_validator("connector", mode="before")
    @classmethod
    def _from_arguments(cls, value: object) -> object:
        """Arguments become a connector that also reads the ``MYSQL_`` variables."""
        return MysqlConnector(**value) if isinstance(value, dict) else value

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        connection = await self.connector.connect()
        if isinstance(connection, aiomysql.MySQLError | OSError):
            return CacheFailure(reason=str(connection))
        async with connection:
            try:
                async with connection.cursor() as cursor:
                    await cursor.execute(_SELECT, (self._derive_key(file),))
                    row = await cursor.fetchone()
            except aiomysql.MySQLError as exc:
                return CacheFailure(reason=str(exc))
        return None if row is None else str(row[0])

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        connection = await self.connector.connect()
        if isinstance(connection, aiomysql.MySQLError | OSError):
            return CacheFailure(reason=str(connection))
        async with connection:
            try:
                async with connection.cursor() as cursor:
                    await cursor.execute(_INSERT, (self._derive_key(file), stored))
            except aiomysql.MySQLError as exc:
                return CacheFailure(reason=str(exc))
        return None

    def _derive_key(self, file: SourceFile) -> str:
        normalized = self.normalizer.normalize(file.source)
        return hashlib.sha256(f"{self.namespace}\0{normalized}".encode()).hexdigest()
