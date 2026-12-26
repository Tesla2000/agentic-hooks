import hashlib
import os
from pathlib import Path

import psycopg
from pydantic import BaseModel, ConfigDict, Field, InstanceOf, field_validator

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer
from agentic_hooks.classifier.cache.postgres._postgres_connector import (
    PostgresConnector,
)
from agentic_hooks.classifier.cache.sqlite import CacheConnector, SqliteCache

_SELECT = (
    "SELECT verdict FROM verdict_events WHERE check_name = %s AND code_hash = %s "
    "ORDER BY id DESC LIMIT 1"
)
_SELECT_ALL = (
    "SELECT DISTINCT ON (code_hash) code_hash, verdict FROM verdict_events "
    "WHERE check_name = %s AND code_hash = ANY(%s::bpchar[]) "
    "ORDER BY code_hash, id DESC"
)
_INSERT = (
    "INSERT INTO verdict_events "
    "(check_name, code_hash, code, label, project, verdict) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)


class PostgresCache[Value: BaseModel](Cache[Value]):
    """Appends every stored value to a PostgreSQL event log and reads the latest.

    A row holds the normalized code, the file it came from (``label``), the
    project and the time. Rows are never updated or deleted. A value is found
    by the hash of the normalized code among the rows of ``namespace``, which
    names the check and not its prompt. A failure names only the error's class,
    because the driver's message can repeat the connection URL.

    Every value read or written is also kept in ``local_copy``, a SQLite file on
    this machine, and a value found there is used without connecting. So a value
    another machine changes later is not seen until that file is deleted.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    namespace: str
    connector: PostgresConnector = Field(default_factory=PostgresConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)
    project: str = Field(
        default_factory=lambda: os.environ.get("CLAUDE_PROJECT_DIR", str(Path.cwd()))
    )
    local_copy: InstanceOf[SqliteCache[Value]] = Field(
        default_factory=lambda data: SqliteCache(
            model_provider=data["model_provider"],
            namespace=data["namespace"],
            normalizer=data["normalizer"],
            connector=CacheConnector(
                path=CacheConnector().path.with_name("postgres_copy.sqlite3")
            ),
        )
    )

    @field_validator("connector", mode="before")
    @classmethod
    def _from_arguments(cls, value: object) -> object:
        """Arguments become a connector that also reads the ``POSTGRES_`` variables."""
        return PostgresConnector(**value) if isinstance(value, dict) else value

    async def get(self, file: SourceFile) -> Value | None | CacheFailure:
        copied = await self.local_copy.get(file)
        if copied is not None:
            return copied
        shared = await super().get(file)
        if shared is None or isinstance(shared, CacheFailure):
            return shared
        failure = await self.local_copy.put(file, shared)
        return shared if failure is None else failure

    async def get_all(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[Value | None, ...] | CacheFailure:
        """Connects only for the files the local copy lacks."""
        copied = await self.local_copy.get_all(files)
        if isinstance(copied, CacheFailure):
            return copied
        missing = tuple(
            file for file, value in zip(files, copied, strict=True) if value is None
        )
        if not missing:
            return copied
        shared = await super().get_all(missing)
        if isinstance(shared, CacheFailure):
            return shared
        for file, value in zip(missing, shared, strict=True):
            if value is None:
                continue
            failure = await self.local_copy.put(file, value)
            if failure is not None:
                return failure
        fetched = iter(shared)
        return tuple(next(fetched) if value is None else value for value in copied)

    async def put(self, file: SourceFile, value: Value) -> None | CacheFailure:
        """The shared database first, so the copy never holds what it does not."""
        failure = await super().put(file, value)
        if failure is not None:
            return failure
        return await self.local_copy.put(file, value)

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        connection = await self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._report_failure(connection)
        async with connection:
            try:
                async with connection.cursor() as cursor:
                    await cursor.execute(
                        _SELECT, (self.namespace, self._derive_key(file))
                    )
                    row = await cursor.fetchone()
            except psycopg.Error as exc:
                return self._report_failure(exc)
        return None if row is None else str(row[0])

    async def _read_all(
        self, files: tuple[SourceFile, ...]
    ) -> tuple[str | None, ...] | CacheFailure:
        """One connection and one query for however many files."""
        connection = await self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._report_failure(connection)
        keys = [self._derive_key(file) for file in files]
        async with connection:
            try:
                async with connection.cursor() as cursor:
                    await cursor.execute(_SELECT_ALL, (self.namespace, keys))
                    rows = await cursor.fetchall()
            except psycopg.Error as exc:
                return self._report_failure(exc)
        latest = {str(key): str(verdict) for key, verdict in rows}
        return tuple(latest.get(key) for key in keys)

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        connection = await self.connector.connect()
        if isinstance(connection, psycopg.Error | OSError):
            return self._report_failure(connection)
        async with connection:
            try:
                async with connection.cursor() as cursor:
                    await cursor.execute(_INSERT, self._record_event(file, stored))
            except psycopg.Error as exc:
                return self._report_failure(exc)
        return None

    def _derive_key(self, file: SourceFile) -> str:
        normalized = self.normalizer.normalize(file.source)
        return hashlib.sha256(normalized.encode()).hexdigest()

    def _record_event(self, file: SourceFile, stored: str) -> tuple[str, ...]:
        return (
            self.namespace,
            self._derive_key(file),
            self.normalizer.normalize(file.source),
            file.label,
            self.project,
            stored,
        )

    @staticmethod
    def _report_failure(error: Exception) -> CacheFailure:
        return CacheFailure(reason=f"PostgreSQL {type(error).__name__}")
