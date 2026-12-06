import hashlib
from contextlib import closing

import psycopg
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_entry import CacheEntry
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer
from agentic_hooks.classifier.cache.postgres._postgres_connector import (
    PostgresConnector,
)

_SELECT = "SELECT cache_value FROM verdicts WHERE cache_key = %s"
_SELECT_MANY = "SELECT cache_key, cache_value FROM verdicts WHERE cache_key = ANY(%s)"
_UPSERT = (
    "INSERT INTO verdicts (cache_key, cache_value) VALUES (%s, %s) "
    "ON CONFLICT (cache_key) DO UPDATE SET cache_value = EXCLUDED.cache_value"
)


class PostgresCache[Value: BaseModel](Cache[Value]):
    """Keeps stored values in a PostgreSQL table, keyed by the file's normalized source.

    ``namespace`` is set by whoever builds the cache. It must identify the
    question being asked, so two questions about the same file never share a
    value. A failure names only the error's class, because the driver's message
    can repeat the connection URL.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    namespace: str
    connector: PostgresConnector = Field(default_factory=PostgresConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)

    @field_validator("connector", mode="before")
    @classmethod
    def _from_arguments(cls, value: object) -> object:
        """Arguments become a connector that also reads the ``POSTGRES_`` variables."""
        return PostgresConnector(**value) if isinstance(value, dict) else value

    def _read(self, file: SourceFile) -> str | None | CacheFailure:
        connection = self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._failure(connection)
        with closing(connection):
            try:
                with connection.cursor() as cursor:
                    cursor.execute(_SELECT, (self._key(file),))
                    row = cursor.fetchone()
            except psycopg.Error as exc:
                return self._failure(exc)
        return None if row is None else str(row[0])

    def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        connection = self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._failure(connection)
        with closing(connection):
            try:
                with connection.cursor() as cursor:
                    cursor.execute(_UPSERT, (self._key(file), stored))
            except psycopg.Error as exc:
                return self._failure(exc)
        return None

    def _read_many(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[str | None, ...] | CacheFailure:
        connection = self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._failure(connection)
        keys = [self._key(file) for file in files]
        with closing(connection):
            try:
                with connection.cursor() as cursor:
                    cursor.execute(_SELECT_MANY, (keys,))
                    found = {str(row[0]): str(row[1]) for row in cursor.fetchall()}
            except psycopg.Error as exc:
                return self._failure(exc)
        return tuple(found.get(key) for key in keys)

    def _write_many(self, entries: tuple[CacheEntry, ...]) -> None | CacheFailure:
        connection = self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._failure(connection)
        with closing(connection):
            try:
                with connection.cursor() as cursor:
                    cursor.executemany(
                        _UPSERT,
                        [(self._key(e.file), e.stored) for e in entries],
                    )
            except psycopg.Error as exc:
                return self._failure(exc)
        return None

    def _key(self, file: SourceFile) -> str:
        normalized = self.normalizer.normalize(file.source)
        return hashlib.sha256(f"{self.namespace}\0{normalized}".encode()).hexdigest()

    @staticmethod
    def _failure(error: Exception) -> CacheFailure:
        return CacheFailure(reason=f"PostgreSQL {type(error).__name__}")
