from pathlib import Path

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.stop_dto_methods import DtoStopHook
from tests import payloads
from tests.fakes import GitRepo, RecordingChecker


class TestDtoStopHook:
    def test_names(self) -> None:
        assert DtoStopHook.identifier == "dto-methods"
        assert DtoStopHook.title == "DTO check"

    async def test_checks_every_changed_readable_file(self, tmp_path: Path) -> None:
        project = GitRepo().make_changed_project(tmp_path)
        checker = RecordingChecker()
        hook = DtoStopHook(
            project=project, state_dir=tmp_path / "state", checker=checker
        )
        (tmp_path / "state").mkdir()
        await hook.run(payloads.stop())
        assert checker.seen == [("a.py", "x = 2\n"), ("b.py", "y = 1\n")]

    async def test_a_report_blocks_the_stop(self, tmp_path: Path) -> None:
        project = GitRepo().make_changed_project(tmp_path)
        (tmp_path / "state").mkdir()
        hook = DtoStopHook(
            project=project,
            state_dir=tmp_path / "state",
            checker=RecordingChecker(message="Blocked: dto\n"),
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
        assert hook.files("s1", "log").read_text() == "Blocked: dto\n"

    async def test_no_report_passes_the_gate(self, tmp_path: Path) -> None:
        project = GitRepo().make_changed_project(tmp_path)
        (tmp_path / "state").mkdir()
        hook = DtoStopHook(
            project=project, state_dir=tmp_path / "state", checker=RecordingChecker()
        )
        hook.files("s1", "count").write_text("2")
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
        assert not hook.files("s1", "count").exists()
