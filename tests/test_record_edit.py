import io
import json
import runpy
import sys
import tempfile
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "record_edit.py"


class TestRecordEditEntrypoint:
    @staticmethod
    def test_records_the_edited_file(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        payload = {
            "tool_input": {"file_path": "src/a.py"},
            "session_id": "rec",
            "transcript_path": "/t",
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        assert exit_info.value.code == 0
        assert (tmp_path / "claude-edited-rec.txt").read_text() == "src/a.py\n"

    @staticmethod
    def test_invalid_payload_records_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        monkeypatch.setattr(sys, "stdin", io.StringIO("{nope"))
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        assert exit_info.value.code == 0
        assert list(tmp_path.glob("claude-edited-*")) == []


class TestRecordEditImport:
    @staticmethod
    def test_importing_the_module_does_not_run_the_hook(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        monkeypatch.setattr(sys, "stdin", io.StringIO("{nope"))
        runpy.run_path(str(_SCRIPT), run_name="imported")
        assert list(tmp_path.glob("claude-edited-*")) == []
