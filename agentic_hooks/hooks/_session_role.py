import json
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class SessionRole(BaseModel):
    """Finds the role a session was given in its transcript title."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    IMPLEMENTATION: ClassVar[str] = "implementation"
    TEST: ClassVar[str] = "test"
    TEST_TDD: ClassVar[str] = "test-tdd"
    TITLE_TYPE: ClassVar[str] = "custom-title"
    PREFIXES: ClassVar[tuple[str, ...]] = (IMPLEMENTATION, TEST_TDD, TEST)

    def find_role(self, session_id: str, transcript: Path) -> str:
        title = self._read_title(session_id, transcript).lower()
        return next(
            (prefix for prefix in self.PREFIXES if title.startswith(prefix)),
            "",
        )

    def _read_title(self, session_id: str, transcript: Path) -> str:
        try:
            lines = transcript.read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        titles = [
            self._read_entry_title(line, session_id)
            for line in lines
            if self.TITLE_TYPE in line
        ]
        return next((title for title in reversed(titles) if title), "")

    def _read_entry_title(self, line: str, session_id: str) -> str:
        try:
            entry = json.loads(line)
        except ValueError:
            return ""
        matches = (
            isinstance(entry, dict)
            and entry.get("type") == self.TITLE_TYPE
            and entry.get("sessionId") == session_id
        )
        title = entry.get("customTitle") if matches else ""
        return title if isinstance(title, str) else ""
