import io
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from cache_connector import CacheConnector
from check_cache import CheckCache
from class_kind import ClassKind
from dto_method_checker import DtoMethodChecker
from jev_classifier import JevClassifier
from stop_dto_methods import StopDtoHook

_GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@example.com")
_VALUE_HOLDER = (
    "class Resources:\n    wood: int\n\n"
    "    def total(self) -> int:\n        return self.wood\n"
)


def _git(project: Path, *arguments: str) -> None:
    subprocess.run((*_GIT, *arguments), cwd=project, check=True, capture_output=True)


class TestStopDtoHookChangedFiles:
    @staticmethod
    def test_lists_modified_and_untracked_python_files_outside_tests(
        tmp_path: Path,
    ) -> None:
        _git(tmp_path, "init", "-q")
        (tmp_path / "a.py").write_text("x = 1\n")
        (tmp_path / "other.txt").write_text("keep\n")
        _git(tmp_path, "add", ".")
        _git(tmp_path, "commit", "-q", "-m", "base")
        (tmp_path / "a.py").write_text("x = 2\n")
        (tmp_path / "b.py").write_text("y = 1\n")
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "t.py").write_text("z = 1\n")
        assert StopDtoHook._changed_python_files(tmp_path) == ("a.py", "b.py")


class TestStopDtoHookMessages:
    @staticmethod
    def test_changed_data_class_with_method_is_reported(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        _git(tmp_path, "init", "-q")
        (tmp_path / "models.py").write_text(_VALUE_HOLDER)
        checker = DtoMethodChecker(cache=CheckCache(connection=None))
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ):
            message = StopDtoHook._messages(checker)
        assert "models.py:1 Resources: total" in message

    @staticmethod
    def test_nothing_changed_has_no_messages(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        _git(tmp_path, "init", "-q")
        checker = DtoMethodChecker(cache=CheckCache(connection=None))
        assert StopDtoHook._messages(checker) == ""

    @staticmethod
    def test_missing_source_file_is_skipped(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert StopDtoHook._source(tmp_path, "gone.py") is None

    @staticmethod
    def test_unreadable_source_is_skipped_not_raised(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        (tmp_path / "bad.py").write_bytes(b"\xff\xfe\x00")
        assert StopDtoHook._source(tmp_path, "bad.py") is None


class TestStopDtoHookDetails:
    @staticmethod
    def test_gate_name_and_title() -> None:
        assert StopDtoHook.gate_name() == "dto-methods"
        assert StopDtoHook.title() == "DTO check"

    @staticmethod
    def test_checker_uses_the_project_cache(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3"
        )
        assert isinstance(StopDtoHook._checker(), DtoMethodChecker)

    @staticmethod
    def test_missing_git_gives_no_changed_files(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        assert StopDtoHook._changed_python_files(tmp_path) == ()

    @staticmethod
    def test_run_passes_when_nothing_changed(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(
            CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3"
        )
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "t"}'))
        _git(tmp_path, "init", "-q")
        assert StopDtoHook.run() == 0


class TestStopDtoHookBlocks:
    @staticmethod
    def test_run_blocks_when_a_changed_file_has_a_data_class_with_methods(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(
            CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3"
        )
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "blk"}'))
        _git(tmp_path, "init", "-q")
        (tmp_path / "models.py").write_text(_VALUE_HOLDER)
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ):
            assert StopDtoHook.run() == 2
