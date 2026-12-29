from pathlib import Path

from agentic_hooks.hooks.context_hook._path_mapper import PathMapper
from agentic_hooks.hooks.context_hook._path_mapping import PathMapping


class TestPathMapper:
    def test_maps_a_host_path_to_the_same_path_under_the_root(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "a.py").write_text("")
        prompt = "look at /home/me/project/src/a.py please"
        assert PathMapper().find_mappings(prompt, tmp_path) == (
            PathMapping("/home/me/project/src/a.py", str(tmp_path / "src" / "a.py")),
        )

    def test_trailing_sentence_dot_is_not_part_of_the_path(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "a.py").write_text("")
        (mapping,) = PathMapper().find_mappings("see /x/a.py.", tmp_path)
        assert mapping.host == "/x/a.py"

    def test_duplicates_are_reported_once(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("")
        assert len(PathMapper().find_mappings("/x/a.py and /x/a.py", tmp_path)) == 1

    def test_paths_that_exist_on_this_machine_are_left_alone(
        self, tmp_path: Path
    ) -> None:
        (tmp_path / "a.py").write_text("")
        existing = tmp_path.parent
        assert PathMapper().find_mappings(f"see {existing}", tmp_path) == ()

    def test_paths_under_the_root_are_left_alone(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("")
        prompt = f"see {tmp_path} and {tmp_path / 'a.py'}"
        assert PathMapper().find_mappings(prompt, tmp_path) == ()

    def test_paths_with_no_counterpart_are_left_alone(self, tmp_path: Path) -> None:
        assert PathMapper().find_mappings("see /x/missing.py", tmp_path) == ()

    def test_relative_paths_are_not_mapped(self, tmp_path: Path) -> None:
        (tmp_path / "a.py").write_text("")
        assert PathMapper().find_mappings("see ./a.py and a.py", tmp_path) == ()

    def test_unreadable_path_counts_as_missing(self, tmp_path: Path) -> None:
        too_long = "/x/" + "a" * 5000
        assert PathMapper().find_mappings(too_long, tmp_path) == ()
