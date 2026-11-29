import io
import json
import runpy
import sys
from contextlib import AbstractContextManager
from pathlib import Path
from unittest.mock import patch

import pytest
from container_check import ContainerCheck
from context_hook import ContextHook
from prompt_reader import PromptReader
from prompt_request import PromptRequest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "translate_host_paths.py"


def _inside_container() -> AbstractContextManager[object]:
    return patch.object(
        ContainerCheck,
        ContainerCheck.inside.__name__,
        autospec=True,
        return_value=True,
    )


class TestPromptReader:
    @staticmethod
    def test_reads_the_prompt() -> None:
        stream = io.StringIO('{"prompt": "hello"}')
        assert PromptReader.read(stream) == PromptRequest("hello")

    @staticmethod
    def test_empty_prompt_is_none() -> None:
        assert PromptReader.read(io.StringIO('{"prompt": ""}')) is None

    @staticmethod
    def test_non_string_prompt_is_none() -> None:
        assert PromptReader.read(io.StringIO('{"prompt": 3}')) is None

    @staticmethod
    def test_invalid_json_is_none() -> None:
        assert PromptReader.read(io.StringIO("{nope")) is None


class TestContainerCheck:
    @staticmethod
    def test_sandbox_variable_means_container(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("IS_SANDBOX", "1")
        assert ContainerCheck.inside() is True

    @staticmethod
    def test_host_without_markers_is_not_container(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        with patch.object(
            Path, Path.exists.__name__, autospec=True, return_value=False
        ):
            assert ContainerCheck.inside() is False


class TestContextHook:
    @staticmethod
    def test_injects_container_path_for_a_host_path(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "a.py").write_text("x")
        stream = io.StringIO('{"prompt": "fix /home/dev/proj/src/a.py"}')
        with _inside_container():
            assert ContextHook.run(stream) == 0
        output = json.loads(capsys.readouterr().out)
        context = output["hookSpecificOutput"]["additionalContext"]
        assert "/home/dev/proj/src/a.py -> " in context
        assert output["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"

    @staticmethod
    def test_no_output_when_no_path_needs_mapping(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        with _inside_container():
            assert ContextHook.run(io.StringIO('{"prompt": "hi"}')) == 0
        assert capsys.readouterr().out == ""

    @staticmethod
    def test_no_output_on_the_host(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        (tmp_path / "a.py").write_text("x")
        with patch.object(
            ContainerCheck, ContainerCheck.inside.__name__, autospec=True,
            return_value=False,
        ):
            ContextHook.run(io.StringIO('{"prompt": "/home/dev/a.py"}'))
        assert capsys.readouterr().out == ""


class TestTranslateHostPathsEntrypoint:
    @staticmethod
    def test_runs_the_hook_from_stdin(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        (tmp_path / "a.py").write_text("x")
        monkeypatch.setattr(
            sys, "stdin", io.StringIO('{"prompt": "/home/dev/a.py"}')
        )
        with _inside_container(), pytest.raises(SystemExit) as exit_info:
            runpy.run_path(str(_SCRIPT), run_name="__main__")
        assert exit_info.value.code == 0
        assert "/home/dev/a.py -> " in capsys.readouterr().out


class TestTranslateHostPathsImport:
    @staticmethod
    def test_importing_the_module_does_not_run_the_hook(
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.setattr(sys, "stdin", io.StringIO('{"prompt": "/home/dev/a.py"}'))
        with _inside_container():
            runpy.run_path(str(_SCRIPT), run_name="imported")
        assert capsys.readouterr().out == ""
