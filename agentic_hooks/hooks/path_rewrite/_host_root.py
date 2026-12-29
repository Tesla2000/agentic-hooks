"""Finds the host path behind the container root in /proc/self/mountinfo."""

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

_OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")


class HostRoot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", validate_by_name=True)

    mountinfo: Path = Path("/proc/self/mountinfo")
    override_path: Path | None = Field(default=None, alias="override")

    def resolve(self, container_root: Path) -> Path | None:
        if self.override_path is not None:
            return self.override_path
        try:
            lines = self.mountinfo.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            return None
        hosts = tuple(
            self._unescape(fields[3])
            for fields in (line.split() for line in lines)
            if len(fields) > 4 and self._unescape(fields[4]) == str(container_root)
        )
        return Path(hosts[-1]) if hosts else None

    @staticmethod
    def _unescape(text: str) -> str:
        return _OCTAL_ESCAPE.sub(lambda match: chr(int(match.group(1), 8)), text)
