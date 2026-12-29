from pathlib import Path

import pytest

from agentic_hooks.hooks.context_hook._container_check import ContainerCheck


class TestContainerCheck:
    def test_marker_file_means_inside(self, tmp_path: Path) -> None:
        marker = tmp_path / "dockerenv"
        marker.write_text("")
        assert ContainerCheck(marker=marker).is_inside()

    def test_sandbox_variable_means_inside(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("IS_SANDBOX", "1")
        assert ContainerCheck(marker=tmp_path / "missing").is_inside()

    def test_neither_means_outside(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        assert not ContainerCheck(marker=tmp_path / "missing").is_inside()
