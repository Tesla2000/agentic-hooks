import io
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from action_verdict import ActionVerdict
from branded_jev_review import BrandedJevReview
from branded_review_checker import BrandedReviewChecker
from changed_python_files import ChangedPythonFiles
from cache_connector import CacheConnector
from check_cache import CheckCache
from stop_branded_actions import StopBrandedActionsHook

_GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@example.com")
_ACTION = (
    "class _Schedule:\n"
    "    def can_be_performed(self, account: A) -> TypeGuard[_B]:\n"
    "        return True\n"
    "    def perform(self, account: _B) -> A:\n"
    "        return account\n"
)


def _git(project: Path, *arguments: str) -> None:
    subprocess.run((*_GIT, *arguments), cwd=project, check=True, capture_output=True)


def _checker() -> BrandedReviewChecker:
    return BrandedReviewChecker(cache=CheckCache(connection=None))


class TestChangedPythonFiles:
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
        assert ChangedPythonFiles.names(tmp_path) == ("a.py", "b.py")

    @staticmethod
    def test_not_a_git_repository_lists_nothing(tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("x = 1\n")
        assert ChangedPythonFiles.names(tmp_path) == ()

    @staticmethod
    def test_missing_git_binary_lists_nothing(tmp_path: Path) -> None:
        with patch.object(subprocess, "run", side_effect=OSError):
            assert ChangedPythonFiles.names(tmp_path) == ()

    @staticmethod
    def test_unreadable_source_is_none(tmp_path: Path) -> None:
        assert ChangedPythonFiles.source(tmp_path, "missing.py") is None
        (tmp_path / "bin.py").write_bytes(b"\xff\xfe")
        assert ChangedPythonFiles.source(tmp_path, "bin.py") is None


class TestStopBrandedActionsHook:
    @staticmethod
    def test_changed_action_is_reviewed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        _git(tmp_path, "init", "-q")
        (tmp_path / "actions.py").write_text(_ACTION)
        with patch.object(
            BrandedJevReview,
            BrandedJevReview.classify.__name__,
            autospec=True,
            return_value=(ActionVerdict.redundant_check,),
        ):
            message = StopBrandedActionsHook._messages(_checker())
        assert "actions.py:1 _Schedule: perform re-checks" in message

    @staticmethod
    def test_no_changed_files_passes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        _git(tmp_path, "init", "-q")
        assert StopBrandedActionsHook._messages(_checker()) == ""

    @staticmethod
    def test_run_blocks_with_exit_code_two(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "s1"}'))
        _git(tmp_path, "init", "-q")
        (tmp_path / "actions.py").write_text(_ACTION)
        with patch.object(
            BrandedJevReview,
            BrandedJevReview.classify.__name__,
            autospec=True,
            return_value=(ActionVerdict.incomplete_check,),
        ), patch.object(
            StopBrandedActionsHook,
            StopBrandedActionsHook._cache.__name__,
            autospec=True,
            return_value=CheckCache(connection=None),
        ):
            assert StopBrandedActionsHook.run() == 2
        assert "Branded action check failed" in capsys.readouterr().err

    @staticmethod
    def test_run_passes_when_clean(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "s2"}'))
        _git(tmp_path, "init", "-q")
        with patch.object(
            StopBrandedActionsHook,
            StopBrandedActionsHook._cache.__name__,
            autospec=True,
            return_value=CheckCache(connection=None),
        ):
            assert StopBrandedActionsHook.run() == 0


class TestStopBrandedActionsWiring:
    @staticmethod
    def test_gate_name_and_title() -> None:
        assert StopBrandedActionsHook.gate_name() == "branded-actions"
        assert StopBrandedActionsHook.title() == "Branded action check"

    @staticmethod
    def test_checker_uses_the_project_cache(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3")
        assert StopBrandedActionsHook._cache().connection is not None

    @staticmethod
    def test_cache_without_a_usable_path_has_no_connection(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        blocker = tmp_path / "file"
        blocker.write_text("x")
        monkeypatch.setattr(CacheConnector, "DEFAULT_PATH", blocker / "c.sqlite3")
        assert StopBrandedActionsHook._cache().connection is None

    @staticmethod
    def test_script_passes_when_nothing_changed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3")
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "e"}'))
        script = (
            Path(__file__).resolve().parents[1]
            / "scripts"
            / "branded_action_check"
            / "stop_branded_actions.py"
        )
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(script), run_name="__main__")
        assert exit_info.value.code == 0
