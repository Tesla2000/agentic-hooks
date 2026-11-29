import io
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from stop_request import StopRequest
from stop_unit_tests import UnitTestGate

_IMPLEMENTATION = "implementation: parser"
_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "stop_unit_tests.py"


def _request(tmp_path: Path, title: str, session: str) -> StopRequest:
    path = tmp_path / f"t-{session}.jsonl"
    entry = {"type": "custom-title", "sessionId": session, "customTitle": title}
    path.write_text(json.dumps(entry) + "\n")
    return StopRequest(session, str(path))


def _feed(monkeypatch: pytest.MonkeyPatch, request: StopRequest) -> None:
    payload = {
        "session_id": request.session_id,
        "transcript_path": request.transcript_path,
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))


def _result(code: int, out: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=(), returncode=code, stdout=out, stderr=""
    )


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "proj"
    (project / "tests" / "unit").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return project


class TestUnitTestGateApplies:
    @staticmethod
    def test_applies_to_implementation_with_unit_dir(
        project: Path, tmp_path: Path
    ) -> None:
        request = _request(tmp_path, _IMPLEMENTATION, "u")
        assert UnitTestGate._applies(request)

    @staticmethod
    def test_skipped_without_unit_dir(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "bare"))
        request = _request(tmp_path, _IMPLEMENTATION, "u")
        assert not UnitTestGate._applies(request)

    @staticmethod
    def test_skipped_for_other_roles(project: Path, tmp_path: Path) -> None:
        request = _request(tmp_path, "test: write cases", "u")
        assert not UnitTestGate._applies(request)


class TestUnitTestGateRun:
    @staticmethod
    def test_other_roles_pass_without_running(
        project: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _feed(monkeypatch, _request(tmp_path, "test: write cases", "o"))
        with patch.object(
            UnitTestGate, UnitTestGate._run_tests.__name__, autospec=True
        ) as run:
            assert UnitTestGate.run() == 0
        run.assert_not_called()

    @staticmethod
    def test_failing_tests_block(
        project: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _feed(monkeypatch, _request(tmp_path, _IMPLEMENTATION, "ut"))
        with patch.object(
            UnitTestGate,
            UnitTestGate._run_tests.__name__,
            autospec=True,
            return_value=_result(1, "FAILED test_a"),
        ):
            assert UnitTestGate.run() == 2
        assert "Unit tests failed (attempt 1/5)" in capsys.readouterr().err

    @staticmethod
    def test_passing_tests_pass(
        project: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _feed(monkeypatch, _request(tmp_path, _IMPLEMENTATION, "ok"))
        with patch.object(
            UnitTestGate,
            UnitTestGate._run_tests.__name__,
            autospec=True,
            return_value=_result(0, "1 passed"),
        ):
            assert UnitTestGate.run() == 0

    @staticmethod
    def test_missing_uv_passes(
        project: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _feed(monkeypatch, _request(tmp_path, _IMPLEMENTATION, "nu"))
        monkeypatch.setenv("PATH", "")
        assert UnitTestGate.run() == 0

    @staticmethod
    def test_run_tests_gives_none_without_uv(
        project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("PATH", "")
        assert UnitTestGate._run_tests() is None


class TestUnitTestGateEntrypoint:
    @staticmethod
    def test_exits_0_when_the_role_is_not_implementation(
        project: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _feed(monkeypatch, _request(tmp_path, "test: write cases", "e"))
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        assert exit_info.value.code == 0
