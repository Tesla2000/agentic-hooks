from pathlib import Path
from unittest.mock import patch

import pytest
from path_mapper import PathMapper
from path_mapping import PathMapping


class TestPathMapper:
    @staticmethod
    def test_maps_a_missing_host_path_to_its_container_path(
        tmp_path: Path,
    ) -> None:
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "a.py").write_text("x")
        mappings = PathMapper.mappings("fix /home/dev/proj/src/a.py", tmp_path)
        assert mappings == (
            PathMapping(
                "/home/dev/proj/src/a.py", str(tmp_path / "src" / "a.py")
            ),
        )

    @staticmethod
    def test_existing_paths_are_not_mapped(tmp_path: Path) -> None:
        assert PathMapper.mappings("see /etc/hostname", tmp_path) == ()

    @staticmethod
    def test_root_and_paths_under_root_are_not_mapped(tmp_path: Path) -> None:
        prompt = f"open {tmp_path} and {tmp_path}/missing.py"
        assert PathMapper.mappings(prompt, tmp_path) == ()

    @staticmethod
    def test_missing_tail_is_not_mapped(tmp_path: Path) -> None:
        assert PathMapper.mappings("see /home/dev/nope/x.py", tmp_path) == ()

    @staticmethod
    def test_trailing_period_is_stripped_and_duplicates_removed(
        tmp_path: Path,
    ) -> None:
        (tmp_path / "a.py").write_text("x")
        prompt = "/home/dev/a.py and again /home/dev/a.py."
        mappings = PathMapper.mappings(prompt, tmp_path)
        assert [mapping.host for mapping in mappings] == ["/home/dev/a.py"]

    @staticmethod
    def test_relative_paths_are_ignored(tmp_path: Path) -> None:
        assert PathMapper.mappings("edit src/a.py", tmp_path) == ()

    @staticmethod
    def test_unreadable_path_counts_as_missing() -> None:
        with patch.object(
            Path, Path.exists.__name__, autospec=True, side_effect=OSError("denied")
        ):
            assert PathMapper._exists(Path("/x")) is False
