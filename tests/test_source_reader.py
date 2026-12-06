from pathlib import Path

import pytest

from agentic_hooks.hooks._source_reader import SourceReader


def test_reads_a_text_file(tmp_path: Path) -> None:
    file = tmp_path / "a.py"
    file.write_text("x = 1\n")
    assert SourceReader().read(file) == "x = 1\n"


def test_missing_file_is_none(tmp_path: Path) -> None:
    assert SourceReader().read(tmp_path / "missing.py") is None


def test_directory_is_none(tmp_path: Path) -> None:
    assert SourceReader().read(tmp_path) is None


def test_undecodable_file_is_none(tmp_path: Path) -> None:
    file = tmp_path / "a.py"
    file.write_bytes(b"\xff\xfe\x00")
    assert SourceReader().read(file) is None


def test_encoding_is_configurable(tmp_path: Path) -> None:
    file = tmp_path / "a.py"
    file.write_bytes("é".encode("latin-1"))
    assert SourceReader(encoding="latin-1").read(file) == "é"


def test_unreadable_file_is_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "a.py"
    file.write_text("x")

    def refuse(self: Path, encoding: str | None = None) -> str:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_text", refuse)
    assert SourceReader().read(file) is None
