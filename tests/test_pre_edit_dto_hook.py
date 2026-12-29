from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.pre_edit_dto_methods import PreEditDtoHook
from tests import payloads
from tests.fakes import RecordingChecker


class TestPreEditDtoHook:
    async def test_checks_the_file_as_it_would_be_after_the_edit(
        self, tmp_path: Path
    ) -> None:
        checker = RecordingChecker()
        hook = PreEditDtoHook(checker=checker)
        await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert checker.checked_files == [(str(tmp_path / "m.py"), "x = 1\n")]

    async def test_blocks_with_the_checkers_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PreEditDtoHook(checker=RecordingChecker(message="Blocked: no\n"))
        code = await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert code == ClaudeExitCode.BLOCKING_ERROR
        assert capsys.readouterr().err == "Blocked: no\n"

    async def test_a_clean_file_passes(self, tmp_path: Path) -> None:
        hook = PreEditDtoHook(checker=RecordingChecker())
        code = await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert code == ClaudeExitCode.SUCCESS

    async def test_test_files_are_never_checked(self, tmp_path: Path) -> None:
        checker = RecordingChecker(message="Blocked\n")
        hook = PreEditDtoHook(checker=checker)
        code = await hook.run(payloads.write(tmp_path / "tests" / "t.py", "x = 1\n"))
        assert code == ClaudeExitCode.SUCCESS
        assert checker.checked_files == []
