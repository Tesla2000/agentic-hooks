# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "typesafe-sdk"]
# ///

import sqlite3
import sys
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cache_connector import CacheConnector
from check_cache import CheckCache
from dto_method_checker import DtoMethodChecker
from edit_payload.edit_preview import EditPreview
from edit_payload.hook_input import HookInput


class PreEditDtoHook(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    EXIT_BLOCK: ClassVar[int] = 2

    checker: DtoMethodChecker

    def run(self, raw: str) -> int:
        payload = EditPreview.parse(raw)
        if not isinstance(payload, HookInput):
            return 0
        message = self._message(payload)
        if not message:
            return 0
        sys.stderr.write(message)
        return self.EXIT_BLOCK

    def _message(self, payload: HookInput) -> str:
        tool = payload.tool_input
        path = Path(tool.file_path)
        if path.suffix != ".py" or "tests" in path.parts:
            return ""
        return self.checker.check(
            tool.file_path, EditPreview.resulting_source(tool)
        )


if __name__ == "__main__":
    connection = CacheConnector.connect(CacheConnector.DEFAULT_PATH)
    hook = PreEditDtoHook(
        checker=DtoMethodChecker(
            cache=CheckCache(
                connection=connection
                if isinstance(connection, sqlite3.Connection)
                else None
            )
        )
    )
    raise SystemExit(hook.run(sys.stdin.read()))
