from pathlib import Path

import pytest
from edit_payload.project_paths import ProjectPaths


class TestProjectPaths:
    @staticmethod
    def test_file_under_project_tests_is_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert ProjectPaths.is_test_file(tmp_path / "tests" / "t.py")

    @staticmethod
    def test_implementation_file_is_not_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
        assert not ProjectPaths.is_test_file(tmp_path / "src" / "a.py")

    @staticmethod
    def test_project_under_a_tests_directory_is_not_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project = tmp_path / "tests" / "my-project"
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
        assert not ProjectPaths.is_test_file(project / "src" / "a.py")

    @staticmethod
    def test_file_outside_project_is_not_exempt(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / "project"))
        assert not ProjectPaths.is_test_file(tmp_path / "tests" / "t.py")
