from pathlib import Path

import pytest

from agentic_hooks.hooks._edit_hook._project_paths import ProjectPaths
from agentic_hooks.hooks._edit_hook._relative_path_finder import RelativePathFinder


class TestProjectPaths:
    def test_path_inside_the_project_is_relative(self, tmp_path: Path) -> None:
        finder = RelativePathFinder()
        project_paths = ProjectPaths(project=tmp_path)
        assert finder.find_relative(project_paths, tmp_path / "a" / "b.py") == "a/b.py"

    def test_path_outside_the_project_has_no_relative_form(
        self, tmp_path: Path
    ) -> None:
        finder = RelativePathFinder()
        project_paths = ProjectPaths(project=tmp_path / "project")
        assert finder.find_relative(project_paths, tmp_path / "other.py") is None

    def test_project_defaults_to_the_environment(self, tmp_path: Path) -> None:
        assert ProjectPaths().project == tmp_path.resolve()

    def test_project_falls_back_to_the_working_directory(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("CLAUDE_PROJECT_DIR")
        assert ProjectPaths().project == Path.cwd().resolve()
