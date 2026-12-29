import hashlib
import sqlite3
from typing import Literal

import aiosqlite
from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._cache_type import CacheType
from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer
from agentic_hooks.classifier.cache.sqlite._cache_connector import CacheConnector

_SELECT = "SELECT value FROM verdict_events WHERE key = ? ORDER BY id DESC LIMIT 1"
_INSERT = "INSERT INTO verdict_events (key, value) VALUES (?, ?)"


class SqliteCache[Value: BaseModel](Cache[Value]):
    """Appends every stored value to a SQLite event log and reads the latest.

    Rows are never updated or deleted. A value is found by the key of the
    file's normalized source.

    ``namespace`` is set by whoever builds the cache. It must identify the
    question being asked, so two questions about the same file never share a
    value.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal[CacheType.SQLITE] = Field(default=CacheType.SQLITE, alias="type")
    namespace: str
    connector: CacheConnector = Field(default_factory=CacheConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        connection = await self.connector.connect()
        if not isinstance(connection, aiosqlite.Connection):
            return CacheFailure(reason=str(connection))
        try:
            cursor = await connection.execute(_SELECT, (self._derive_key(file),))
            row = await cursor.fetchone()
        except sqlite3.Error as exc:
            return CacheFailure(reason=str(exc))
        finally:
            await connection.close()
        return None if row is None else str(row[0])

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        connection = await self.connector.connect()
        if not isinstance(connection, aiosqlite.Connection):
            return CacheFailure(reason=str(connection))
        try:
            await connection.execute(_INSERT, (self._derive_key(file), stored))
        except sqlite3.Error as exc:
            return CacheFailure(reason=str(exc))
        finally:
            await connection.close()
        return None

    def _derive_key(self, file: SourceFile) -> str:
        normalized = self.normalizer.normalize(file.source)
        return hashlib.sha256(f"{self.namespace}\0{normalized}".encode()).hexdigest()
