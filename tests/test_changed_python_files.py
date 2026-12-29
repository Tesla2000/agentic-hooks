import subprocess
from pathlib import Path

from agentic_hooks.hooks._changed_python_files import ChangedPythonFiles
from agentic_hooks.hooks._command_result import CommandResult
from agentic_hooks.hooks._command_runner import CommandRunner


class _Scripted(CommandRunner):
    result: CommandResult | None

    def run(
        self,
        command: tuple[str, ...],
        cwd: Path | None = None,
        timeout: float | None = None,
    ) -> CommandResult | None:
        return self.result


def _git(project: Path, *arguments: str) -> None:
    subprocess.run(
        ("git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments),
        cwd=project,
        check=True,
        capture_output=True,
    )


def test_lists_changed_and_untracked_python_files_outside_tests(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    (project / "tests").mkdir(parents=True)
    _git(project, "init")
    for name in ("kept.py", "gone.py", "notes.txt", "tests/test_a.py"):
        (project / name).write_text("x = 1\n")
    _git(project, "add", ".")
    _git(project, "commit", "-m", "init")
    (project / "kept.py").write_text("x = 2\n")
    (project / "notes.txt").write_text("changed\n")
    (project / "tests" / "test_a.py").write_text("x = 2\n")
    (project / "gone.py").unlink()
    (project / "new.py").write_text("y = 1\n")
    assert ChangedPythonFiles().list_names(project) == ("kept.py", "new.py")


def test_git_failure_means_no_names(tmp_path: Path) -> None:
    result = CommandResult(returncode=128, stdout="a.py\n", stderr="fatal")
    assert (
        ChangedPythonFiles(runner=_Scripted(result=result)).list_names(tmp_path) == ()
    )


def test_git_that_cannot_run_means_no_names(tmp_path: Path) -> None:
    assert ChangedPythonFiles(runner=_Scripted(result=None)).list_names(tmp_path) == ()


def test_source_reads_a_file_under_the_project(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x = 1\n")
    files = ChangedPythonFiles()
    assert files.read_source(tmp_path, "a.py") == "x = 1\n"
    assert files.read_source(tmp_path, "missing.py") is None
