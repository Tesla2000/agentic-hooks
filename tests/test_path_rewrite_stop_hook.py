import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.path_rewrite import PathRewriteStopHook
from tests import payloads
from tests.fakes import PathRewriteSetup

SETUP = PathRewriteSetup()


class TestPathRewriteStopHook:
    async def test_blocks_and_lists_the_paths_when_the_message_has_them(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PathRewriteStopHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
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
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        payload = payloads.stop(last_message="/workspace/a.py", stop_hook_active=True)
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        output = json.loads(capsys.readouterr().out)
        assert "/workspace/a.py" in output["systemMessage"]

    async def test_passes_when_the_message_has_no_container_paths(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PathRewriteStopHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        payload = payloads.stop(last_message="all good")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().err == ""

    async def test_passes_without_a_message(self, tmp_path: Path) -> None:
        hook = PathRewriteStopHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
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
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_outside_check(tmp_path),
        )
        payload = payloads.stop(last_message="/workspace/a.py")
        assert await hook.run(payload) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().err == ""

    async def test_other_events_are_ignored(self, tmp_path: Path) -> None:
        hook = PathRewriteStopHook(
            rewriter=SETUP.build_rewriter(),
            container_check=SETUP.build_inside_check(tmp_path),
        )
        assert (
            await hook.run(payloads.prompt("/workspace/a.py")) == ClaudeExitCode.SUCCESS
        )
