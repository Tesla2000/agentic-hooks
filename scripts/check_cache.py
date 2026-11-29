# ruff: file-ignore[implicit-namespace-package]

import sqlite3
from typing import ClassVar

from cache_key import CacheKey
from pydantic import BaseModel, ConfigDict, InstanceOf


class CheckCache(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    SELECT: ClassVar[str] = (
        "SELECT value FROM checks WHERE namespace = ? AND digest = ?"
    )
    UPSERT: ClassVar[str] = (
        "INSERT OR REPLACE INTO checks (namespace, digest, value) "
        "VALUES (?, ?, ?)"
    )

    connection: InstanceOf[sqlite3.Connection] | None

    def get(self, key: CacheKey) -> str | None:
        if self.connection is None:
            return None
        try:
            row = self.connection.execute(self.SELECT, key).fetchone()
        except sqlite3.Error:
            return None
        return None if row is None else str(row[0])

    def put(self, key: CacheKey, value: str) -> None:
        if self.connection is None:
            return
        try:
            self.connection.execute(self.UPSERT, (*key, value))
        except sqlite3.Error:
            return
