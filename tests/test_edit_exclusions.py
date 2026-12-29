from pathlib import Path

from agentic_hooks.hooks._edit_hook import EditExclusionMatcher, EditExclusions
from agentic_hooks.hooks._edit_hook._project_paths import ProjectPaths


class TestEditExclusions:
    def test_test_files_are_excluded(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(project_paths=ProjectPaths(project=tmp_path))
        matcher = EditExclusionMatcher()
        assert matcher.is_excluded(exclusions, tmp_path / "tests" / "a.py")
        assert matcher.is_excluded(exclusions, tmp_path / "pkg" / "tests" / "a.py")

    def test_other_files_are_not(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(project_paths=ProjectPaths(project=tmp_path))
        matcher = EditExclusionMatcher()
        assert not matcher.is_excluded(exclusions, tmp_path / "pkg" / "a.py")

    def test_files_outside_the_project_are_never_excluded(self, tmp_path: Path) -> None:
        exclusions = EditExclusions(
            patterns=("*",), project_paths=ProjectPaths(project=tmp_path / "p")
        )
        assert not EditExclusionMatcher().is_excluded(exclusions, tmp_path / "other.py")
