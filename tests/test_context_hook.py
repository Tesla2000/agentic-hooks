import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.context_hook import ContextHook
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from tests import payloads


class TestContextHook:
    @pytest.fixture(name="inside_container")
    def build_inside_container(self, tmp_path: Path) -> ContainerCheck:
        marker = tmp_path / "dockerenv"
        marker.write_text("")
        return ContainerCheck(marker=marker)

    async def test_emits_the_mapping_as_additional_context(
        self,
        tmp_path: Path,
        inside_container: ContainerCheck,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "a.py").write_text("")
        hook = ContextHook(root=tmp_path, container_check=inside_container)
        code = await hook.run(payloads.prompt("fix /home/me/p/src/a.py"))
        assert code == ClaudeExitCode.SUCCESS
        output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert output["hookEventName"] == "UserPromptSubmit"
        assert (
            f"/home/me/p/src/a.py -> {tmp_path / 'src' / 'a.py'}"
            in output["additionalContext"]
        )

    async def test_silent_when_nothing_maps(
        self,
        tmp_path: Path,
        inside_container: ContainerCheck,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        hook = ContextHook(root=tmp_path, container_check=inside_container)
        assert await hook.run(payloads.prompt("hello")) == ClaudeExitCode.SUCCESS
        assert capsys.readouterr().out == ""

    async def test_silent_outside_the_container(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.delenv("IS_SANDBOX", raising=False)
        (tmp_path / "a.py").write_text("")
        outside = ContainerCheck(marker=tmp_path / "missing")
        hook = ContextHook(root=tmp_path, container_check=outside)
        await hook.run(payloads.prompt("see /x/a.py"))
        assert capsys.readouterr().out == ""

    async def test_other_events_are_ignored(
        self, tmp_path: Path, inside_container: ContainerCheck
    ) -> None:
        hook = ContextHook(root=tmp_path, container_check=inside_container)
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS

    def test_root_defaults_to_the_environment(self, tmp_path: Path) -> None:
        assert ContextHook().root == tmp_path
