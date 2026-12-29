"""A user can bring their own cache, classifier and hook to the hooks runner."""

import io
import json
import sys
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest
from claude_code_payloads import HookPayload
from pydantic_settings import CliApp

from agentic_hooks import ClaudeExitCode
from agentic_hooks.classifier import ClassificationFailure, Classifier, SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.hooks import Hook
from agentic_hooks.hooks.dto_method_check import CheckSuite
from agentic_hooks.hooks.dto_method_check._class_criteria import ClassCriteria
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.factory import HookFactory
from agentic_hooks.hooks.pre_edit_dto_methods import PreEditDtoHook
from agentic_hooks.runner import HooksRunner
from tests import payloads
from tests.fakes import FactoryConfig

_DTO_WITH_A_METHOD = "class Resources:\n    wood: int\n\n    def total(self) -> int:\n        return self.wood\n"

_ASKED: list[str] = []
_STORED: dict[tuple[str, str], str] = {}


@pytest.fixture(autouse=True)
def _forget() -> Iterator[None]:
    _ASKED.clear()
    _STORED.clear()
    yield
    _ASKED.clear()
    _STORED.clear()


class _RememberingCache(Cache[ClassVerdicts]):
    """The user's cache: a module-level dict, kept apart per namespace."""

    namespace: str

    async def _read(self, file: SourceFile) -> str | None | CacheFailure:
        return _STORED.get((self.namespace, file.source))

    async def _write(self, file: SourceFile, stored: str) -> None | CacheFailure:
        _STORED[(self.namespace, file.source)] = stored
        return None


class _Convinced(Classifier[ClassVerdicts]):
    """The user's classifier: every class is a data class."""

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> ClassVerdicts | ClassificationFailure:
        _ASKED.append(file.label)
        model = self.model_provider.get_model()
        return model.model_validate(dict.fromkeys(model.model_fields, 1.0))


class _Greets(Hook):
    """The user's hook: says hello to the session."""

    async def _run(self, payload: HookPayload) -> ClaudeExitCode:
        sys.stdout.write(f"hello:{payload.session_id}\n")
        return ClaudeExitCode.SUCCESS


class _CacheFactory(CacheFactory[ClassVerdicts]):
    """The built-in caches, and the user's under the type ``remembering``."""

    def create_cache(
        self,
        config: Mapping[str, object],  # ignore
    ) -> Cache[ClassVerdicts]:
        if config.get("type") != "remembering":
            return super().create_cache(config)
        arguments = {name: value for name, value in config.items() if name != "type"}
        return _RememberingCache.model_validate(arguments)


class _ClassifierFactory(ClassifierFactory[ClassVerdicts]):
    """The built-in classifiers, and the user's under the type ``convinced``."""

    def create_classifier(
        self,
        config: Mapping[str, object],  # ignore
    ) -> Classifier[ClassVerdicts]:
        if config.get("type") != "convinced":
            return super().create_classifier(config)
        arguments = {name: value for name, value in config.items() if name != "type"}
        return _Convinced.model_validate(arguments)


class _HookFactory:
    """The built-in hooks, and the user's."""

    def create_hook(self, config: Mapping[str, object]) -> Hook:  # ignore
        match config["type"]:
            case "greets":
                return _Greets()
            case "dto_hook_with_instances":
                provider = ClassCriteria()
                classifier = _Convinced(
                    model_provider=provider,
                    cache=_RememberingCache(model_provider=provider, namespace="mine"),
                )
                return PreEditDtoHook(
                    checker=CheckSuite(
                        checkers=(DtoMethodChecker(classifier=classifier),)
                    )
                )
            case "dto_hook_with_types":
                checker = DtoMethodChecker(
                    cache_factory=_CacheFactory(),
                    classifier_factory=_ClassifierFactory(),
                    cache_config=config["cache"],
                    classifier_config=config["classifier"],
                )
                return PreEditDtoHook(checker=CheckSuite(checkers=(checker,)))
            case _:
                return HookFactory().create_hook(config)


class _Runner(HooksRunner):
    @classmethod
    def _create_hook_factory(cls) -> _HookFactory:
        return _HookFactory()


def _run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    hooks: list[FactoryConfig],
) -> int | str | None:
    payload = payloads.write(tmp_path / "m.py", _DTO_WITH_A_METHOD)
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload.model_dump_json()))
    with pytest.raises(SystemExit) as exit_info:
        CliApp.run(
            _Runner,
            cli_args=[
                "--hooks",
                json.dumps([hook.model_dump(exclude_none=True) for hook in hooks]),
            ],
        )
    return exit_info.value.code


def test_a_user_hook_runs_beside_the_built_in_ones(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hooks: list[FactoryConfig] = [
        FactoryConfig(type="greets"),
        FactoryConfig(type="context_hook"),
    ]
    assert _run(monkeypatch, tmp_path, hooks) == ClaudeExitCode.SUCCESS
    assert capsys.readouterr().out == "hello:s1\n"


def test_a_user_cache_and_classifier_can_be_injected_into_a_built_in_hook(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hooks: list[FactoryConfig] = [
        FactoryConfig(type="greets"),
        FactoryConfig(type="dto_hook_with_instances"),
    ]
    assert _run(monkeypatch, tmp_path, hooks) == ClaudeExitCode.BLOCKING_ERROR
    captured = capsys.readouterr()
    assert captured.out == "hello:s1\n"
    assert "Resources" in captured.err
    assert len(_ASKED) == 1
    assert len(_STORED) == 1


def test_a_user_cache_and_classifier_can_be_chosen_by_the_hook_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hooks: list[FactoryConfig] = [
        FactoryConfig(
            type="dto_hook_with_types",
            classifier={"type": "convinced"},
            cache={"type": "remembering"},
        )
    ]
    assert _run(monkeypatch, tmp_path, hooks) == ClaudeExitCode.BLOCKING_ERROR
    assert "Resources" in capsys.readouterr().err
    assert len(_ASKED) == 1
    ((namespace, _),) = _STORED
    assert namespace == "FileCriteria"


def test_the_user_cache_answers_the_next_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    hooks: list[FactoryConfig] = [
        FactoryConfig(
            type="dto_hook_with_types",
            classifier={"type": "convinced"},
            cache={"type": "remembering"},
        )
    ]
    _run(monkeypatch, tmp_path, hooks)
    _run(monkeypatch, tmp_path, hooks)
    assert len(_ASKED) == 1


def test_the_built_in_types_still_work_through_the_user_factories(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    hooks: list[FactoryConfig] = [
        FactoryConfig(
            type="dto_hook_with_types",
            classifier={"type": "convinced"},
            cache={"type": "sqlite", "connector": {"path": str(tmp_path / "c.db")}},
        )
    ]
    assert _run(monkeypatch, tmp_path, hooks) == ClaudeExitCode.BLOCKING_ERROR
    assert (tmp_path / "c.db").is_file()
    assert _STORED == {}
