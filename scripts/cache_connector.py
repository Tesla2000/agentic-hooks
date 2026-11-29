# ruff: file-ignore[implicit-namespace-package]

import os
import sqlite3
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class CacheConnector(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    DEFAULT_PATH: ClassVar[Path] = (
        Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()
        / ".claude"
        / "cache"
        / "dto_checks.sqlite3"
    )
    SCHEMA: ClassVar[str] = (
        "PRAGMA journal_mode=WAL; "
        "CREATE TABLE IF NOT EXISTS checks ("
        "namespace TEXT NOT NULL, digest TEXT NOT NULL, value TEXT NOT NULL, "
        "PRIMARY KEY (namespace, digest));"
    )

    @classmethod
    def connect(
        cls, path: Path
    ) -> sqlite3.Connection | sqlite3.Error | OSError:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(path, isolation_level=None)
            connection.executescript(cls.SCHEMA)
        except (sqlite3.Error, OSError) as exc:
            return exc
        return connection
