# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "typesafe-sdk"]
# ///

import sqlite3
import sys
from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

SCRIPTS = Path(__file__).resolve().parents[1]
for folder in (SCRIPTS, SCRIPTS / "dto_method_check"):
    sys.path.insert(0, str(folder))

from cache_connector import CacheConnector
from check_cache import CheckCache
from edit_payload.edit_preview import EditPreview
from edit_payload.hook_input import HookInput
from edit_payload.project_paths import ProjectPaths
from name_review_checker import NameReviewChecker
from review_entry import ReviewFile


class PreEditMethodNamesHook(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid"
    )

    EXIT_BLOCK: ClassVar[int] = 2

    checker: NameReviewChecker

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
        if path.suffix != ".py" or ProjectPaths.is_test_file(path):
            return ""
        file = ReviewFile(
            label=tool.file_path, source=EditPreview.resulting_source(tool)
        )
        return self.checker.check((file,))


if __name__ == "__main__":
    connection = CacheConnector.connect(CacheConnector.DEFAULT_PATH)
    hook = PreEditMethodNamesHook(
        checker=NameReviewChecker(
            cache=CheckCache(
                connection=connection
                if isinstance(connection, sqlite3.Connection)
                else None
            )
        )
    )
    raise SystemExit(hook.run(sys.stdin.read()))
