import json
from pathlib import Path

import pytest

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks.context_hook import ContextHook
from agentic_hooks.hooks.context_hook._container_check import ContainerCheck
from agentic_hooks.hooks.context_hook._path_mapper import PathMapper
from agentic_hooks.hooks.context_hook._path_mapping import PathMapping
from tests import payloads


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


class TestContextHook:
    @pytest.fixture
    def inside_container(self, tmp_path: Path) -> ContainerCheck:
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
