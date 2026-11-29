import io
import json
import runpy
import sys
from pathlib import Path

import pytest
from cache_connector import CacheConnector

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
_TWO_PUBLIC = "class One:\n    pass\n\n\nclass Two:\n    pass\n"


def _write_payload(file_path: Path, content: str) -> str:
    return json.dumps(
        {
            "tool_name": "Write",
            "tool_input": {"file_path": str(file_path), "content": content},
        }
    )


class TestPublicClassEntrypoint:
    @staticmethod
    def test_blocks_two_public_classes_from_stdin(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        payload = _write_payload(tmp_path / "m.py", _TWO_PUBLIC)
        monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
        script = _SCRIPTS / "public_class_check" / "check_public_classes.py"
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(script), run_name="__main__")
        assert exit_info.value.code == 2
        assert "2 public classes" in capsys.readouterr().err


class TestPreEditDtoEntrypoint:
    @staticmethod
    def test_test_file_passes_from_stdin(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(
            CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3"
        )
        payload = _write_payload(tmp_path / "tests" / "t.py", "class A: pass\n")
        monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
        script = _SCRIPTS / "dto_method_check" / "pre_edit_dto_methods.py"
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(script), run_name="__main__")
        assert exit_info.value.code == 0


class TestStopDtoEntrypoint:
    @staticmethod
    def test_passes_when_nothing_changed(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(
            CacheConnector, "DEFAULT_PATH", tmp_path / "c.sqlite3"
        )
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "e"}'))
        script = _SCRIPTS / "dto_method_check" / "stop_dto_methods.py"
        with pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(script), run_name="__main__")
        assert exit_info.value.code == 0
