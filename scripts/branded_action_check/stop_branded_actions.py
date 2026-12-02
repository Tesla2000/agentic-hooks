# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic>=2", "typesafe-sdk"]
# ///

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dto_method_check"))

from branded_review_checker import BrandedReviewChecker
from cache_connector import CacheConnector
from changed_python_files import ChangedPythonFiles
from check_cache import CheckCache
from review_entry import ReviewFile
from stop_gate import StopGate


class StopBrandedActionsHook(StopGate):
    @classmethod
    def gate_name(cls) -> str:
        return "branded-actions"

    @classmethod
    def title(cls) -> str:
        return "Branded action check"

    @classmethod
    def run(cls) -> int:
        request = cls.read_request(sys.stdin)
        messages = cls._messages(BrandedReviewChecker(cache=cls._cache()))
        if not messages:
            return cls.pass_gate(request.session_id)
        return cls.block(request.session_id, messages)

    @staticmethod
    def _cache() -> CheckCache:
        connection = CacheConnector.connect(CacheConnector.DEFAULT_PATH)
        return CheckCache(
            connection=connection
            if isinstance(connection, sqlite3.Connection)
            else None
        )

    @staticmethod
    def _messages(checker: BrandedReviewChecker) -> str:
        project = StopGate.project_dir()
        files = tuple(
            ReviewFile(label=path, source=source)
            for path in ChangedPythonFiles.names(project)
            if (source := ChangedPythonFiles.source(project, path)) is not None
        )
        return checker.check(files)


if __name__ == "__main__":
    sys.exit(StopBrandedActionsHook.run())
