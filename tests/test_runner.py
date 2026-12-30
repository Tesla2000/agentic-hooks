import io
import json
import runpy
import sys
from collections.abc import Mapping

import pytest
from claude_code_payloads import HookPayload
from pydantic import ValidationError
from pydantic_settings import CliApp

from agentic_hooks import ClaudeExitCode
from agentic_hooks.hooks import Hook
from agentic_hooks.runner import HooksRunner
from tests import payloads


class _Records(Hook):
    code: ClaudeExitCode
    name: str

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        sys.stdout.write(f"{self.name}:{payload.session_id}\n")
        return self.code


class _Prints(_Records):
    """Prints a JSON object, as a hook does."""

    key: str

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        sys.stdout.write(json.dumps({self.key: self.name}) + "\n")
        return self.code


class _Factory:
    def create_hook(self, config: Mapping[str, object]) -> Hook:  # ignore
        code = ClaudeExitCode(config["code"])
        name = str(config["name"])
        if "key" in config:
            return _Prints(code=code, name=name, key=str(config["key"]))
        return _Records(code=code, name=name)


class _Runner(HooksRunner):
    @classmethod
    def _create_hook_factory(cls) -> _Factory:
        return _Factory()


def _hooks(*codes: ClaudeExitCode) -> str:
    return json.dumps(
        [{"name": f"h{i}", "code": int(code)} for i, code in enumerate(codes)]
    )


def _run(
    monkeypatch: pytest.MonkeyPatch, stdin: str, hooks: str
) -> pytest.ExceptionInfo[SystemExit]:
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    with pytest.raises(SystemExit) as exit_info:
        CliApp.run(_Runner, cli_args=["--hooks", hooks])
    return exit_info


def test_hooks_run_in_order_on_the_same_payload(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = payloads.stop(session_id="abc")
    hooks = _hooks(ClaudeExitCode.SUCCESS, ClaudeExitCode.SUCCESS)
    exit_info = _run(monkeypatch, payload.model_dump_json(), hooks)
    assert exit_info.value.code == ClaudeExitCode.SUCCESS
    assert capsys.readouterr().out == "h0:abc\nh1:abc\n"


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (("systemMessage", "systemMessage"), {"systemMessage": "a\nb"}),
        (("one", "two"), {"one": "a", "two": "b"}),
    ],
    ids=["messages", "other-fields"],
)
def test_the_json_of_several_hooks_is_merged_into_one_object(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    keys: tuple[str, str],
    expected: Mapping[str, str],
) -> None:
    hooks = json.dumps(
        [{"name": name, "code": 0, "key": key} for name, key in zip("ab", keys)]
    )
    _run(monkeypatch, payloads.stop().model_dump_json(), hooks)
    assert json.loads(capsys.readouterr().out) == expected


def test_the_exit_code_is_the_most_severe_of_the_hooks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hooks = _hooks(
        ClaudeExitCode.NON_BLOCKING_ERROR,
        ClaudeExitCode.BLOCKING_ERROR,
        ClaudeExitCode.SUCCESS,
    )
    exit_info = _run(monkeypatch, payloads.stop().model_dump_json(), hooks)
    assert exit_info.value.code == ClaudeExitCode.BLOCKING_ERROR


def test_no_hooks_succeed(monkeypatch: pytest.MonkeyPatch) -> None:
    exit_info = _run(monkeypatch, payloads.stop().model_dump_json(), "[]")
    assert exit_info.value.code == ClaudeExitCode.SUCCESS


@pytest.mark.parametrize(
    "stdin",
    [
        "not json",
        "{}",
        json.dumps({**payloads.stop().model_dump(mode="json"), "surprise": 1}),
    ],
)
def test_an_unrecognised_payload_blocks_without_running_any_hook(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stdin: str,
) -> None:
    exit_info = _run(monkeypatch, stdin, _hooks(ClaudeExitCode.SUCCESS))
    assert exit_info.value.code == ClaudeExitCode.BLOCKING_ERROR
    captured = capsys.readouterr()
    assert captured.err.startswith("Unrecognised hook payload:")
    assert captured.out == ""


def test_hooks_that_are_not_a_list_of_mappings_are_not_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    with pytest.raises(ValidationError):
        _Runner(_cli_parse_args=False, hooks=5)


def test_the_module_runs_the_default_factory(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["agentic_hooks", "--hooks", "[]"])
    monkeypatch.setattr(sys, "stdin", io.StringIO(payloads.stop().model_dump_json()))
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("agentic_hooks", run_name="__main__")
    assert exit_info.value.code == ClaudeExitCode.SUCCESS


def test_the_module_builds_real_hooks(monkeypatch: pytest.MonkeyPatch) -> None:
    config = json.dumps([{"type": "context_hook"}])
    monkeypatch.setattr(sys, "argv", ["agentic_hooks", "--hooks", config])
    monkeypatch.setattr(
        sys, "stdin", io.StringIO(payloads.prompt("hello").model_dump_json())
    )
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("agentic_hooks", run_name="__main__")
    assert exit_info.value.code == ClaudeExitCode.SUCCESS


def test_importing_the_module_does_not_run_it() -> None:
    namespace = runpy.run_module(
        "agentic_hooks.__main__", run_name="agentic_hooks.imported"
    )
    assert "_DefaultHooksRunner" in namespace
