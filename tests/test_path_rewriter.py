from pathlib import Path

from agentic_hooks.hooks.path_rewrite._host_root import HostRoot
from agentic_hooks.hooks.path_rewrite._path_replacement import PathReplacement
from agentic_hooks.hooks.path_rewrite._path_rewriter import PathRewriter
from agentic_hooks.hooks.path_rewrite._path_style import PathStyle
from tests.fakes import PathRewriteSetup

SETUP = PathRewriteSetup()


class TestPathRewriter:
    def test_host_style_maps_paths_under_the_root(self) -> None:
        assert SETUP.build_rewriter().rewrite("see /workspace/a/b.py") == (
            "see /home/me/proj/a/b.py"
        )

    def test_relative_style_drops_the_root(self) -> None:
        assert SETUP.build_rewriter(PathStyle.RELATIVE).rewrite(
            "see /workspace/a/b.py"
        ) == ("see a/b.py")

    def test_unknown_host_root_falls_back_to_relative(self, tmp_path: Path) -> None:
        rewriter = PathRewriter(
            root=PathRewriteSetup.container,
            host_root=HostRoot(mountinfo=tmp_path / "missing"),
        )
        assert rewriter.rewrite("see /workspace/a.py") == "see a.py"

    def test_the_root_itself_is_mapped(self) -> None:
        assert SETUP.build_rewriter().rewrite("open /workspace") == (
            "open /home/me/proj"
        )

    def test_line_suffix_is_kept(self) -> None:
        assert SETUP.build_rewriter().rewrite("/workspace/a.py:12") == (
            "/home/me/proj/a.py:12"
        )

    def test_sentence_end_dot_is_kept(self) -> None:
        assert SETUP.build_rewriter().rewrite("see /workspace/a.py.") == (
            "see /home/me/proj/a.py."
        )

    def test_dotted_directory_names_are_mapped(self) -> None:
        assert SETUP.build_rewriter().rewrite("/workspace/.claude/x.md") == (
            "/home/me/proj/.claude/x.md"
        )

    def test_a_longer_name_that_starts_with_the_root_is_left_alone(self) -> None:
        text = "/workspace-other/a.py /workspace.bak/a.py"
        assert SETUP.build_rewriter().rewrite(text) == text

    def test_a_path_inside_another_path_is_left_alone(self) -> None:
        text = "/host/workspace/a.py foo/workspace"
        assert SETUP.build_rewriter().rewrite(text) == text

    def test_find_reports_each_path_once(self) -> None:
        assert SETUP.build_rewriter().find("/workspace/a.py and /workspace/a.py") == (
            PathReplacement(
                container="/workspace/a.py", replacement="/home/me/proj/a.py"
            ),
        )

    def test_find_is_empty_without_paths(self) -> None:
        assert SETUP.build_rewriter().find("no paths here") == ()

    def test_root_defaults_to_the_environment(self, tmp_path: Path) -> None:
        assert PathRewriter().root == tmp_path
