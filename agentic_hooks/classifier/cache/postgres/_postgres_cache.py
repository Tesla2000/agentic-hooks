import hashlib
import os
from pathlib import Path

import psycopg
from pydantic import BaseModel, ConfigDict, Field, field_validator

from agentic_hooks.classifier._source_file import SourceFile
from agentic_hooks.classifier.cache._cache import Cache
from agentic_hooks.classifier.cache._cache_failure import CacheFailure
from agentic_hooks.classifier.cache._source_normalizer import SourceNormalizer
from agentic_hooks.classifier.cache.postgres._postgres_connector import (
    PostgresConnector,
)

_SELECT = (
    "SELECT verdict FROM verdict_events WHERE check_name = %s AND code_hash = %s "
    "ORDER BY id DESC LIMIT 1"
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
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    namespace: str
    connector: PostgresConnector = Field(default_factory=PostgresConnector)
    normalizer: SourceNormalizer = Field(default_factory=SourceNormalizer)
    project: str = Field(
        default_factory=lambda: os.environ.get("CLAUDE_PROJECT_DIR", str(Path.cwd()))
    )

    @field_validator("connector", mode="before")
    @classmethod
    def _from_arguments(cls, value: object) -> object:
        """Arguments become a connector that also reads the ``POSTGRES_`` variables."""
        return PostgresConnector(**value) if isinstance(value, dict) else value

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
