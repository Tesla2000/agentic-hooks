import io
import json
import runpy
import sys
from pathlib import Path

import pytest
from guard_file_edits import EditRequest, FileGuard, GuardHook, SessionRole

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "guard_file_edits.py"

_IMPLEMENTATION_TITLE = "implementation: fix parser"


def _transcript(tmp_path: Path, title: str, session: str = "s1") -> Path:
    path = tmp_path / "t.jsonl"
    entry = {"type": "custom-title", "sessionId": session, "customTitle": title}
    path.write_text(json.dumps(entry) + "\n")
    return path


def _request(tmp_path: Path, file_path: str, title: str) -> EditRequest:
    return EditRequest(
        file_path=file_path,
        session_id="s1",
        transcript_path=str(_transcript(tmp_path, title)),
    )


class TestEditRequest:
    @staticmethod
    def test_reads_file_path_and_session() -> None:
        payload = {
            "tool_input": {"file_path": "/p/a.py"},
            "session_id": "s",
            "transcript_path": "/t",
        }
        request = EditRequest.read(io.StringIO(json.dumps(payload)))
        assert request == EditRequest("/p/a.py", "s", "/t")

    @staticmethod
    def test_notebook_path_is_used_when_no_file_path() -> None:
        payload = {
            "tool_input": {"notebook_path": "/p/n.ipynb"},
            "session_id": "s",
            "transcript_path": "/t",
        }
        request = EditRequest.read(io.StringIO(json.dumps(payload)))
        assert request is not None
        assert request.file_path == "/p/n.ipynb"

    @staticmethod
    def test_incomplete_payload_is_none() -> None:
        assert EditRequest.read(io.StringIO('{"session_id": "s"}')) is None

    @staticmethod
    def test_invalid_json_is_none() -> None:
        assert EditRequest.read(io.StringIO("{nope")) is None


class TestSessionRole:
    @staticmethod
    def test_role_comes_from_the_session_title(tmp_path: Path) -> None:
        transcript = _transcript(tmp_path, "test-tdd: cover parser")
        assert SessionRole.of("s1", transcript) == SessionRole.TEST_TDD

    @staticmethod
    def test_latest_title_wins(tmp_path: Path) -> None:
        path = tmp_path / "t.jsonl"
        older = {"type": "custom-title", "sessionId": "s1", "customTitle": "test: a"}
        newer = {"type": "custom-title", "sessionId": "s1", "customTitle": "implementation: b"}
        path.write_text(json.dumps(older) + "\n" + json.dumps(newer) + "\n")
        assert SessionRole.of("s1", path) == SessionRole.IMPLEMENTATION

    @staticmethod
    def test_other_session_titles_are_ignored(tmp_path: Path) -> None:
        transcript = _transcript(tmp_path, "implementation: x", session="other")
        assert SessionRole.of("s1", transcript) == ""

    @staticmethod
    def test_missing_transcript_has_no_role(tmp_path: Path) -> None:
        assert SessionRole.of("s1", tmp_path / "missing.jsonl") == ""

    @staticmethod
    def test_unparsable_title_line_is_skipped(tmp_path: Path) -> None:
        path = tmp_path / "t.jsonl"
        path.write_text("custom-title not json\n")
        assert SessionRole.of("s1", path) == ""


class TestFileGuard:
    @staticmethod
    def test_implementation_may_not_touch_tests(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        request = _request(tmp_path, "tests/test_a.py", _IMPLEMENTATION_TITLE)
        assert "may not modify tests/" in FileGuard.blocked_reason(request)

    @staticmethod
    def test_implementation_may_edit_source(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        request = _request(tmp_path, "src/a.py", _IMPLEMENTATION_TITLE)
        assert FileGuard.blocked_reason(request) == ""

    @staticmethod
    def test_test_role_is_limited_to_tests(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        blocked = _request(tmp_path, "src/a.py", "test: write cases")
        allowed = _request(tmp_path, "tests/test_a.py", "test: write cases")
        assert "only modify files under tests/" in FileGuard.blocked_reason(blocked)
        assert FileGuard.blocked_reason(allowed) == ""

    @staticmethod
    def test_test_tdd_is_limited_to_unit_tests(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        allowed = _request(tmp_path, "tests/unit/test_a.py", "test-tdd: x")
        blocked = _request(tmp_path, "tests/e2e/test_a.py", "test-tdd: x")
        assert FileGuard.blocked_reason(allowed) == ""
        assert "test-tdd sessions" in FileGuard.blocked_reason(blocked)

    @staticmethod
    def test_claude_config_is_always_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        request = _request(tmp_path, ".claude/settings.json", _IMPLEMENTATION_TITLE)
        assert FileGuard.blocked_reason(request) == ""

    @staticmethod
    def test_session_without_role_is_unrestricted(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        request = _request(tmp_path, "tests/test_a.py", "random title")
        assert FileGuard.blocked_reason(request) == ""

    @staticmethod
    def test_file_outside_project_is_not_inside_tests(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "proj"))
        request = _request(tmp_path, "/elsewhere/tests/x.py", "test: x")
        assert "only modify files under tests/" in FileGuard.blocked_reason(request)


class TestGuardHook:
    @staticmethod
    def test_blocked_edit_exits_2_with_reason(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        payload = {
            "tool_input": {"file_path": "tests/test_a.py"},
            "session_id": "s1",
            "transcript_path": str(_transcript(tmp_path, _IMPLEMENTATION_TITLE)),
        }
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
        assert GuardHook.run() == 2
        assert "may not modify" in capsys.readouterr().err

    @staticmethod
    def test_unparsable_payload_passes(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("sys.stdin", io.StringIO("{nope"))
        assert GuardHook.run() == 0


class TestGuardEntrypoint:
    @staticmethod
    def test_blocked_edit_exits_with_2(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        payload = {
            "tool_input": {"file_path": "tests/test_a.py"},
            "session_id": "s1",
            "transcript_path": str(_transcript(tmp_path, _IMPLEMENTATION_TITLE)),
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        assert exit_info.value.code == 2
