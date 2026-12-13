import hashlib
import sqlite3
from contextlib import closing

from pydantic import BaseModel, ConfigDict, Field

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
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

    namespace: str
    connector: CacheConnector = Field(default_factory=CacheConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)

    def _read(self, file: SourceFile) -> str | None | CacheFailure:
        connection = self.connector.connect()
        if not isinstance(connection, sqlite3.Connection):
            return CacheFailure(reason=str(connection))
        with closing(connection):
            try:
                row = connection.execute(_SELECT, (self._key(file),)).fetchone()
            except sqlite3.Error as exc:
                return CacheFailure(reason=str(exc))
        return None if row is None else str(row[0])

    def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        connection = self.connector.connect()
        if not isinstance(connection, sqlite3.Connection):
            return CacheFailure(reason=str(connection))
        with closing(connection):
            try:
                connection.execute(_INSERT, (self._key(file), stored))
            except sqlite3.Error as exc:
                return CacheFailure(reason=str(exc))
        return None

    def _key(self, file: SourceFile) -> str:
        normalized = self.normalizer.normalize(file.source)
        return hashlib.sha256(f"{self.namespace}\0{normalized}".encode()).hexdigest()
