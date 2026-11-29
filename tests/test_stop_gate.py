import io
import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from stop_gate import StopGate
from stop_request import StopRequest


class _Gate(StopGate):
    @classmethod
    def gate_name(cls) -> str:
        return "test-gate"

    @classmethod
    def title(cls) -> str:
        return "Test gate"

    @classmethod
    def run(cls) -> int:
        return 0


@pytest.fixture
def temp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


class TestStopGateRequest:
    @staticmethod
    def test_reads_session_and_transcript() -> None:
        stream = io.StringIO('{"session_id": "s1", "transcript_path": "/t"}')
        assert _Gate.read_request(stream) == StopRequest("s1", "/t")

    @staticmethod
    def test_invalid_json_uses_unknown_session() -> None:
        assert _Gate.read_request(io.StringIO("{nope")) == StopRequest(
            "unknown", ""
        )

    @staticmethod
    def test_non_string_fields_are_empty() -> None:
        stream = io.StringIO('{"session_id": 3}')
        assert _Gate.read_request(stream) == StopRequest("unknown", "")


class TestStopGateProjectDir:
    @staticmethod
    def test_uses_claude_project_dir(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert _Gate.project_dir() == tmp_path.resolve()


class TestStopGateEdits:
    @staticmethod
    def test_records_and_lists_project_files_only(
        temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project = temp_dir / "proj"
        project.mkdir()
        (project / "a.py").write_text("x")
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
        _Gate.record_edit("s", "a.py")
        _Gate.record_edit("s", "/elsewhere/outside.py")
        _Gate.record_edit("s", "missing.py")
        assert _Gate.edited_files("s") == ["a.py"]

    @staticmethod
    def test_no_log_means_no_edits(temp_dir: Path) -> None:
        assert _Gate.edited_files("never") == []

    @staticmethod
    def test_clear_removes_the_log(temp_dir: Path) -> None:
        _Gate.record_edit("c", "a.py")
        _Gate.clear_edits("c")
        assert not _Gate.edits_path("c").exists()

    @staticmethod
    def test_unwritable_log_is_ignored(temp_dir: Path) -> None:
        _Gate.edits_path("d").mkdir()
        _Gate.record_edit("d", "a.py")


class TestStopGatePassAndBlock:
    @staticmethod
    def test_pass_clears_counter_and_log(temp_dir: Path) -> None:
        _Gate.counter_path("p").write_text("2")
        _Gate.log_path("p").write_text("old")
        assert _Gate.pass_gate("p") == 0
        assert not _Gate.counter_path("p").exists()
        assert not _Gate.log_path("p").exists()

    @staticmethod
    def test_first_failure_blocks_with_attempt_count(
        temp_dir: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _Gate.block("b", "boom\n") == 2
        err = capsys.readouterr().err
        assert "Test gate failed (attempt 1/5)" in err
        assert _Gate.log_path("b").read_text() == "boom\n"

    @staticmethod
    def test_sixth_failure_lets_the_stop_happen(
        temp_dir: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with patch.object(_Gate, _Gate.alarm.__name__, autospec=True):
            codes = [_Gate.block("x", "fail") for _ in range(6)]
        assert codes == [2, 2, 2, 2, 2, 0]
        out = capsys.readouterr().out
        assert "failed 6 times in a row" in json.loads(out)["systemMessage"]

    @staticmethod
    def test_unwritable_counter_still_blocks(temp_dir: Path) -> None:
        _Gate.counter_path("u").mkdir()
        assert _Gate.block("u", "fail") == 2

    @staticmethod
    def test_unreadable_counter_counts_as_zero(temp_dir: Path) -> None:
        _Gate.counter_path("v").write_text("not a number")
        assert _Gate._failure_count("v") == 0

    @staticmethod
    def test_output_tail_keeps_last_lines() -> None:
        output = "\n".join(str(i) for i in range(100))
        assert _Gate._tail(output).splitlines()[0] == "20"
        assert len(_Gate._tail(output).splitlines()) == 80

    @staticmethod
    def test_unwritable_log_is_ignored(temp_dir: Path) -> None:
        _Gate.log_path("l").mkdir()
        _Gate._save_output("l", "output")


class TestStopGateAlarm:
    @staticmethod
    def test_runs_the_alarm_script() -> None:
        with patch.object(subprocess, subprocess.run.__name__, autospec=True) as run:
            _Gate.alarm()
        assert run.call_args.args[0] == ("bash", str(_Gate.ALARM_SCRIPT))

    @staticmethod
    def test_missing_bash_is_ignored() -> None:
        with patch.object(
            subprocess, subprocess.run.__name__, autospec=True,
            side_effect=OSError("no bash"),
        ):
            _Gate.alarm()
