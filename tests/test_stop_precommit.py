import io
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from stop_precommit import PrecommitGate

_GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@example.com")
_CONFIG = "repos: []\n"


def _git(project: Path, *arguments: str) -> None:
    subprocess.run(
        (*_GIT, *arguments), cwd=project, check=True, capture_output=True
    )


def _result(code: int, out: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=(), returncode=code, stdout=out, stderr=""
    )


def _feed(monkeypatch: pytest.MonkeyPatch, session: str) -> None:
    monkeypatch.setattr(
        sys, "stdin", io.StringIO(json.dumps({"session_id": session}))
    )


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    _git(project, "init", "-q")
    (project / "a.py").write_text("x = 1\n")
    _git(project, "add", ".")
    _git(project, "commit", "-q", "-m", "base")
    return project


class TestPrecommitChangedFiles:
    @staticmethod
    def test_lists_modified_and_untracked_files(project: Path) -> None:
        (project / "a.py").write_text("x = 2\n")
        (project / "new.py").write_text("y = 1\n")
        assert PrecommitGate.changed_files("s") == ["a.py", "new.py"]

    @staticmethod
    def test_falls_back_to_edit_log_without_git(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        PrecommitGate.record_edit("f", "a.py")
        monkeypatch.setenv("PATH", "")
        assert PrecommitGate.changed_files("f") == ["a.py"]

    @staticmethod
    def test_git_failure_is_none(project: Path) -> None:
        assert PrecommitGate._git_names(project, ("no-such-command",)) is None

    @staticmethod
    def test_missing_git_is_none(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        assert PrecommitGate._git_names(project, ("status",)) is None


class TestPrecommitRun:
    @staticmethod
    def test_no_changes_passes(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (project / ".pre-commit-config.yaml").write_text(_CONFIG)
        _feed(monkeypatch, "n")
        assert PrecommitGate.run() == 0

    @staticmethod
    def test_no_config_passes_without_running(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (project / "a.py").write_text("x = 2\n")
        _feed(monkeypatch, "nc")
        with patch.object(
            PrecommitGate, PrecommitGate._run_precommit.__name__, autospec=True
        ) as run:
            assert PrecommitGate.run() == 0
        run.assert_not_called()

    @staticmethod
    def test_failing_precommit_blocks(
        project: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (project / ".pre-commit-config.yaml").write_text(_CONFIG)
        (project / "a.py").write_text("x = 2\n")
        _feed(monkeypatch, "pc")
        with patch.object(
            PrecommitGate,
            PrecommitGate._run_precommit.__name__,
            autospec=True,
            return_value=_result(1, out="ruff: E501"),
        ):
            assert PrecommitGate.run() == 2
        assert "pre-commit failed (attempt 1/5)" in capsys.readouterr().err

    @staticmethod
    def test_passing_precommit_clears_edits(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (project / ".pre-commit-config.yaml").write_text(_CONFIG)
        (project / "a.py").write_text("x = 2\n")
        PrecommitGate.record_edit("ok", "a.py")
        _feed(monkeypatch, "ok")
        with patch.object(
            PrecommitGate,
            PrecommitGate._run_precommit.__name__,
            autospec=True,
            return_value=_result(0),
        ):
            assert PrecommitGate.run() == 0
        assert not PrecommitGate.edits_path("ok").exists()


class TestPrecommitCommand:
    @staticmethod
    def test_missing_uv_gives_no_result(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        assert PrecommitGate._run_precommit(["a.py"]) is None


class TestPrecommitUnrunnable:
    @staticmethod
    def test_missing_runner_passes_the_gate(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (project / ".pre-commit-config.yaml").write_text(_CONFIG)
        (project / "a.py").write_text("x = 2\n")
        _feed(monkeypatch, "mr")
        with patch.object(
            PrecommitGate,
            PrecommitGate._run_precommit.__name__,
            autospec=True,
            return_value=None,
        ):
            assert PrecommitGate.run() == 0


class TestPrecommitEntrypoint:
    @staticmethod
    def test_exits_0_with_nothing_changed(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (project / ".pre-commit-config.yaml").write_text(_CONFIG)
        _feed(monkeypatch, "ep")
        script = Path(__file__).resolve().parents[1] / "scripts" / "stop_precommit.py"
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(script), run_name="__main__")
        assert exit_info.value.code == 0
