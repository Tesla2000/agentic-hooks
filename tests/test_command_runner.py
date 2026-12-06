import sys
from pathlib import Path

from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._command_runner import CommandRunner

_PYTHON = sys.executable


def test_run_captures_output_and_exit_code() -> None:
    script = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"
    result = CommandRunner().run((_PYTHON, "-c", script))
    assert result == CommandResult(returncode=3, stdout="out\n", stderr="err\n")


def test_run_uses_the_working_directory(tmp_path: Path) -> None:
    result = CommandRunner().run(
        (_PYTHON, "-c", "import os; print(os.getcwd())"), cwd=tmp_path
    )
    assert result is not None
    assert Path(result.stdout.strip()).resolve() == tmp_path.resolve()


def test_missing_program_is_none() -> None:
    assert CommandRunner().run(("definitely-not-a-program-xyz",)) is None


def test_timeout_is_none() -> None:
    assert (
        CommandRunner().run((_PYTHON, "-c", "import time; time.sleep(5)"), timeout=0.2)
        is None
    )


def test_run_with_input_feeds_stdin() -> None:
    script = "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read().upper())"
    result = CommandRunner().run_with_input((_PYTHON, "-c", script), b"abc")
    assert result == CommandResult(returncode=0, stdout="ABC", stderr="")


def test_run_with_input_decodes_undecodable_output_leniently() -> None:
    script = "import sys; sys.stdout.buffer.write(b'\\xff')"
    result = CommandRunner().run_with_input((_PYTHON, "-c", script), b"")
    assert result is not None
    assert result.stdout == "�"


def test_run_with_input_missing_program_is_none() -> None:
    assert (
        CommandRunner().run_with_input(("definitely-not-a-program-xyz",), b"") is None
    )


def test_available_finds_programs_on_the_path() -> None:
    runner = CommandRunner()
    assert runner.available("sh")
    assert not runner.available("definitely-not-a-program-xyz")


def test_command_result_output_joins_both_streams() -> None:
    assert CommandResult(returncode=1, stdout="a", stderr="b").output == "ab"
