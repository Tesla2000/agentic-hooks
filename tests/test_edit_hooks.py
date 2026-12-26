from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks._edit_hook import EditExclusions
from agentic_hooks.hooks._edit_hook._project_paths import ProjectPaths
from agentic_hooks.hooks.check_public_classes import PublicClassHook
from tests import payloads

_TWO_PUBLIC = "class One:\n    pass\n\n\nclass Two:\n    pass\n"
_ONE_PUBLIC = "class One:\n    pass\n\n\nclass _Two:\n    pass\n"


class TestProjectPaths:
    def test_path_inside_the_project_is_relative(self, tmp_path: Path) -> None:
        paths = ProjectPaths(project=tmp_path)
        assert paths.find_relative(tmp_path / "a" / "b.py") == "a/b.py"

    def test_path_outside_the_project_has_no_relative_form(
        self, tmp_path: Path
    ) -> None:
        paths = ProjectPaths(project=tmp_path / "project")
        assert paths.find_relative(tmp_path / "other.py") is None

    def test_project_defaults_to_the_environment(self, tmp_path: Path) -> None:
        assert ProjectPaths().project == tmp_path.resolve()

    def test_project_falls_back_to_the_working_directory(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("CLAUDE_PROJECT_DIR")
        assert ProjectPaths().project == Path.cwd().resolve()


class TestEditExclusions:
    def test_test_files_are_excluded(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(project_paths=ProjectPaths(project=tmp_path))
        assert exclusions.is_excluded(tmp_path / "tests" / "a.py")
        assert exclusions.is_excluded(tmp_path / "pkg" / "tests" / "a.py")

    def test_other_files_are_not(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(project_paths=ProjectPaths(project=tmp_path))
        assert not exclusions.is_excluded(tmp_path / "pkg" / "a.py")

    def test_files_outside_the_project_are_never_excluded(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(
            patterns=("*",), project_paths=ProjectPaths(project=tmp_path / "p")
        )
        assert not exclusions.is_excluded(tmp_path / "other.py")


class TestPublicClassHook:
    async def test_blocks_a_write_with_too_many_public_classes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        payload = payloads.write(tmp_path / "m.py", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.BLOCKING_ERROR
        err = capsys.readouterr().err
        assert "would define 2 public classes (One, Two)" in err
        assert "the limit is 1 per module" in err

    async def test_allows_one_public_class_and_private_ones(
        self, tmp_path: Path
    ) -> None:
        payload = payloads.write(tmp_path / "m.py", _ONE_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_limit_is_configurable(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.py", _TWO_PUBLIC)
        hook = PublicClassHook(max_public_classes=2)
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS

    async def test_source_that_does_not_parse_passes(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.py", "class (:\n")
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_edit_is_judged_on_the_resulting_file(self, tmp_path: Path) -> None:
        file = tmp_path / "m.py"
        file.write_text(_ONE_PUBLIC)
        payload = payloads.edit(file, "class _Two", "class Two")
        assert await PublicClassHook().run(payload) == ClaudeExitCode.BLOCKING_ERROR

    async def test_test_files_are_exempt(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "tests" / "m.py", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_other_suffixes_are_exempt(self, tmp_path: Path) -> None:
        payload = payloads.write(tmp_path / "m.txt", _TWO_PUBLIC)
        assert await PublicClassHook().run(payload) == ClaudeExitCode.SUCCESS

    async def test_other_events_are_ignored(self) -> None:
        assert await PublicClassHook().run(payloads.stop()) == ClaudeExitCode.SUCCESS
