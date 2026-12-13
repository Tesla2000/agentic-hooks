import os
import sqlite3
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


def _default_path() -> Path:
    return (
        Path(os.environ.get("CLAUDE_PROJECT_DIR", Path.cwd())).resolve()
        / ".claude"
        / "cache"
        / "dto_checks.sqlite3"
    )


class CacheConnector(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path = Field(default_factory=_default_path)
    schema_sql: str = (
        "PRAGMA journal_mode=WAL; "
        "CREATE TABLE IF NOT EXISTS verdict_events ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
        "key TEXT NOT NULL, value TEXT NOT NULL); "
        "CREATE INDEX IF NOT EXISTS verdict_events_lookup "
        "ON verdict_events (key, id);"
    )

    def connect(self) -> sqlite3.Connection | sqlite3.Error | OSError:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, isolation_level=None)
            connection.executescript(self.schema_sql)
        except (sqlite3.Error, OSError) as exc:
            return exc
        return connection
