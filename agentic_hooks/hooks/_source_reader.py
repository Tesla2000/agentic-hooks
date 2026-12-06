from pathlib import Path

from pydantic import BaseModel, ConfigDict


class SourceReader(BaseModel):
    """Reads a text file. None when it is missing or cannot be decoded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    encoding: str = "utf-8"

    def read(self, path: Path) -> str | None:
        try:
            return path.read_text(encoding=self.encoding) if path.is_file() else None
        except (OSError, UnicodeDecodeError):
            return None
