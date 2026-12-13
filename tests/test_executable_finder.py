import os

import pytest
from pathlib import Path

from agentic_hooks.hooks._executable_finder import ExecutableFinder


def _executable(directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


def test_finds_a_program_in_the_given_directories(tmp_path: Path) -> None:
    program = _executable(tmp_path / "bin", "tool-xyz")
    assert ExecutableFinder().find("tool-xyz", (tmp_path / "bin",)) == program


def test_falls_back_to_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = _executable(tmp_path / "on-path", "tool-xyz")
    monkeypatch.setenv("PATH", f"{tmp_path / 'on-path'}{os.pathsep}/usr/bin")
    assert ExecutableFinder().find("tool-xyz") == program


def test_a_missing_program_is_none() -> None:
    assert ExecutableFinder().find("definitely-not-a-program-xyz") is None
