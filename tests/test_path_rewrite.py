import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.path_rewrite import (
    AskUserQuestionPathHook,
    PathRewriteStopHook,
)
from agentic_hooks.hooks.path_rewrite._host_root import HostRoot
from agentic_hooks.hooks.path_rewrite._path_replacement import PathReplacement
from agentic_hooks.hooks.path_rewrite._path_rewriter import PathRewriter
from agentic_hooks.hooks.path_rewrite._path_style import PathStyle
from tests import payloads

CONTAINER = Path("/workspace")
HOST = Path("/home/me/proj")


def _rewriter(style: PathStyle = PathStyle.HOST) -> PathRewriter:
    return PathRewriter(
        root=CONTAINER,
        style=style,
        host_root=HostRoot(override=HOST),
    )


def _inside(tmp_path: Path) -> ContainerCheck:
    marker = tmp_path / "dockerenv"
    marker.write_text("")
    return ContainerCheck(marker=marker)


def _outside(tmp_path: Path) -> ContainerCheck:
    return ContainerCheck(marker=tmp_path / "missing")


class TestHostRoot:
    def test_override_wins(self, tmp_path: Path) -> None:
        override = tmp_path / "host"
        assert HostRoot(override=override).resolve(CONTAINER) == override

    def test_mount_point_gives_the_host_root(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "6329 6319 259:2 /home/me/proj /workspace rw,relatime - ext4 /dev/sda rw\n"
        )
        assert HostRoot(mountinfo=mountinfo).resolve(CONTAINER) == HOST

    def test_octal_escapes_are_decoded(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "6329 6319 259:2 /home/me/my\\040proj /workspace rw - ext4 /dev/sda rw\n"
        )
        assert HostRoot(mountinfo=mountinfo).resolve(CONTAINER) == Path(
            "/home/me/my proj"
        )

    def test_last_matching_mount_wins(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text(
            "1 1 0:1 /old /workspace rw - ext4 /dev/sda rw\n"
            "2 1 0:1 /new /workspace rw - ext4 /dev/sda rw\n"
        )
        assert HostRoot(mountinfo=mountinfo).resolve(CONTAINER) == Path("/new")

    def test_other_mounts_are_ignored(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_text("1 1 0:1 / /tmp rw - tmpfs tmpfs rw\nshort line\n")
        assert HostRoot(mountinfo=mountinfo).resolve(CONTAINER) is None

    def test_missing_mountinfo_gives_none(self, tmp_path: Path) -> None:
        assert HostRoot(mountinfo=tmp_path / "missing").resolve(CONTAINER) is None

    def test_undecodable_mountinfo_gives_none(self, tmp_path: Path) -> None:
        mountinfo = tmp_path / "mountinfo"
        mountinfo.write_bytes(b"\xff\xfe\n")
        assert HostRoot(mountinfo=mountinfo).resolve(CONTAINER) is None


class TestPathRewriter:
    def test_host_style_maps_paths_under_the_root(self) -> None:
        assert _rewriter().rewrite("see /workspace/a/b.py") == (
            "see /home/me/proj/a/b.py"
        )

    def test_relative_style_drops_the_root(self) -> None:
        assert _rewriter(PathStyle.RELATIVE).rewrite("see /workspace/a/b.py") == (
            "see a/b.py"
        )

    def test_unknown_host_root_falls_back_to_relative(self, tmp_path: Path) -> None:
        rewriter = PathRewriter(
            root=CONTAINER,
            host_root=HostRoot(mountinfo=tmp_path / "missing"),
        )
        assert rewriter.rewrite("see /workspace/a.py") == "see a.py"

    def test_the_root_itself_is_mapped(self) -> None:
        assert _rewriter().rewrite("open /workspace") == "open /home/me/proj"

    def test_line_suffix_is_kept(self) -> None:
        assert _rewriter().rewrite("/workspace/a.py:12") == "/home/me/proj/a.py:12"

    def test_sentence_end_dot_is_kept(self) -> None:
        assert _rewriter().rewrite("see /workspace/a.py.") == (
            "see /home/me/proj/a.py."
        )

    def test_dotted_directory_names_are_mapped(self) -> None:
        assert _rewriter().rewrite("/workspace/.claude/x.md") == (
            "/home/me/proj/.claude/x.md"
        )

    def test_a_longer_name_that_starts_with_the_root_is_left_alone(self) -> None:
        text = "/workspace-other/a.py /workspace.bak/a.py"
        assert _rewriter().rewrite(text) == text

    def test_a_path_inside_another_path_is_left_alone(self) -> None:
        text = "/host/workspace/a.py foo/workspace"
        assert _rewriter().rewrite(text) == text

    def test_find_reports_each_path_once(self) -> None:
        assert _rewriter().find("/workspace/a.py and /workspace/a.py") == (
            PathReplacement(
                container="/workspace/a.py", replacement="/home/me/proj/a.py"
            ),
        )

    def test_find_is_empty_without_paths(self) -> None:
        assert _rewriter().find("no paths here") == ()

    def test_root_defaults_to_the_environment(self, tmp_path: Path) -> None:
        assert PathRewriter().root == tmp_path


class TestPathRewriteStopHook:
    async def test_blocks_and_lists_the_paths_when_the_message_has_them(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        message = "edit /workspace/a.py"
        code = await hook.run(payloads.stop(last_message=message))
        assert code == ClaudeExitCode.BLOCKING_ERROR
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "/workspace/a.py -> /home/me/proj/a.py" in captured.err

    async def test_lets_the_stop_through_once_it_is_already_restating(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        payload = payloads.stop(last_message="/workspace/a.py", stop_hook_active=True)
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        output = json.loads(capsys.readouterr().out)
        assert "/workspace/a.py" in output["systemMessage"]

    async def test_passes_when_the_message_has_no_container_paths(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        payload = payloads.stop(last_message="all good")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().err == ""

    async def test_passes_without_a_message(self, tmp_path: Path) -> None:
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS

    async def test_silent_outside_the_container(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_outside(tmp_path)
        )
        payload = payloads.stop(last_message="/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().err == ""

    async def test_other_events_are_ignored(self, tmp_path: Path) -> None:
        hook = PathRewriteStopHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        assert (
            await hook.run(payloads.prompt("/workspace/a.py")) == ClaudeExitCode.SUCCESS
        )


class TestAskUserQuestionPathHook:
    async def test_rewrites_the_question_input(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        payload = payloads.ask_user_question("Edit /workspace/a.py?", "/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert output["hookEventName"] == "PreToolUse"
        assert "permissionDecision" not in output
        (question,) = output["updatedInput"]["questions"]
        assert question["question"] == "Edit /home/me/proj/a.py?"
        assert question["options"][0]["label"] == "/home/me/proj/a.py"
        assert question["multiSelect"] is False

    async def test_silent_when_nothing_changes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        payload = payloads.ask_user_question("Proceed?", "yes")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().out == ""

    async def test_silent_outside_the_container(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        hook = AskUserQuestionPathHook(
            rewriter=_rewriter(), container_check=_outside(tmp_path)
        )
        payload = payloads.ask_user_question("/workspace/a.py?", "/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().out == ""

    async def test_other_events_are_ignored(self, tmp_path: Path) -> None:
        hook = AskUserQuestionPathHook(
            rewriter=_rewriter(), container_check=_inside(tmp_path)
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
