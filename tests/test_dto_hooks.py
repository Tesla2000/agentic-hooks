import subprocess
from pathlib import Path

import pytest
from pydantic import PrivateAttr, ValidationError

from agentic_hooks import ClaudeExitCode
from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier._luna import LunaClassifier
from agentic_hooks.classifier.cache.mysql import MysqlCache
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.hooks.dto_method_check import (
    ActionVerdicts,
    CheckSuite,
    FileChecker,
)
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.factory import HookFactory
from agentic_hooks.hooks.pre_edit_dto_methods import PreEditDtoHook
from agentic_hooks.hooks.stop_dto_methods import DtoStopHook
from agentic_hooks.hooks.stop_file_checks import FileChecksStopHook
from agentic_hooks.hooks.stop_typeguard_actions import TypeguardActionsStopHook
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests import payloads
from tests.fakes import FakeClassifier


class _Recorder(FileChecker):
    """Reports ``message`` and remembers the files it was given."""

    message: str = ""
    _seen: list[tuple[str, str]] = PrivateAttr(default_factory=list)

    @property
    def seen(self) -> list[tuple[str, str]]:
        return self._seen

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        self._seen.extend((file.label, file.source) for file in files)
        return self.message


def _git(project: Path, *arguments: str) -> None:
    subprocess.run(
        ("git", "-c", "user.name=t", "-c", "user.email=t@t", *arguments),
        cwd=project,
        check=True,
        capture_output=True,
    )


def _changed_project(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    (tmp_path / "a.py").write_text("x = 2\n")
    (tmp_path / "b.py").write_text("y = 1\n")
    (tmp_path / "broken.py").write_bytes(b"\xff\xfe")
    return tmp_path


class TestPreEditDtoHook:
    async def test_checks_the_file_as_it_would_be_after_the_edit(
        self, tmp_path: Path
    ) -> None:
        checker = _Recorder()
        hook = PreEditDtoHook(checker=checker)
        await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert checker.seen == [(str(tmp_path / "m.py"), "x = 1\n")]

    async def test_blocks_with_the_checkers_message(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        hook = PreEditDtoHook(checker=_Recorder(message="Blocked: no\n"))
        code = await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert code == ClaudeExitCode.BLOCKING_ERROR
        assert capsys.readouterr().err == "Blocked: no\n"

    async def test_a_clean_file_passes(self, tmp_path: Path) -> None:
        hook = PreEditDtoHook(checker=_Recorder())
        code = await hook.run(payloads.write(tmp_path / "m.py", "x = 1\n"))
        assert code == ClaudeExitCode.SUCCESS

    async def test_test_files_are_never_checked(self, tmp_path: Path) -> None:
        checker = _Recorder(message="Blocked\n")
        hook = PreEditDtoHook(checker=checker)
        code = await hook.run(payloads.write(tmp_path / "tests" / "t.py", "x = 1\n"))
        assert code == ClaudeExitCode.SUCCESS
        assert checker.seen == []


class TestDtoStopHook:
    def test_names(self) -> None:
        assert DtoStopHook.identify() == "dto-methods"
        assert DtoStopHook.title() == "DTO check"

    async def test_checks_every_changed_readable_file(self, tmp_path: Path) -> None:
        project = _changed_project(tmp_path)
        checker = _Recorder()
        hook = DtoStopHook(
            project=project, state_dir=tmp_path / "state", checker=checker
        )
        (tmp_path / "state").mkdir()
        await hook.run(payloads.stop())
        assert checker.seen == [("a.py", "x = 2\n"), ("b.py", "y = 1\n")]

    async def test_a_report_blocks_the_stop(self, tmp_path: Path) -> None:
        project = _changed_project(tmp_path)
        (tmp_path / "state").mkdir()
        hook = DtoStopHook(
            project=project,
            state_dir=tmp_path / "state",
            checker=_Recorder(message="Blocked: dto\n"),
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
        assert hook.locate_log("s1").read_text() == "Blocked: dto\n"

    async def test_no_report_passes_the_gate(self, tmp_path: Path) -> None:
        project = _changed_project(tmp_path)
        (tmp_path / "state").mkdir()
        hook = DtoStopHook(
            project=project, state_dir=tmp_path / "state", checker=_Recorder()
        )
        hook.locate_counter("s1").write_text("2")
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS
        assert not hook.locate_counter("s1").exists()


class TestTypeguardActionsStopHook:
    def test_names(self) -> None:
        assert TypeguardActionsStopHook.identify() == "branded-actions"
        assert TypeguardActionsStopHook.title() == "Branded action check"

    async def test_a_reported_action_blocks_the_stop(self, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q")
        (tmp_path / "state").mkdir()
        (tmp_path / "actions.py").write_text(
            "class _Wait:\n"
            "    def can_be_performed(self, a: A) -> bool:\n        return True\n"
            "    def perform(self, a: A) -> A:\n        return a\n"
        )
        checker = BrandedReviewChecker(
            classifier=FakeClassifier(
                ActionVerdicts(redundant_check=0, incomplete_check=0, unbranded=0)
            )
        )
        hook = TypeguardActionsStopHook(
            project=tmp_path, state_dir=tmp_path / "state", checker=checker
        )
        assert await hook.run(payloads.stop()) == ClaudeExitCode.BLOCKING_ERROR
        assert "must return TypeGuard" in hook.locate_log("s1").read_text()

    async def test_no_actions_pass_the_gate(self, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q")
        (tmp_path / "state").mkdir()
        (tmp_path / "plain.py").write_text("x = 1\n")
        hook = TypeguardActionsStopHook(project=tmp_path, state_dir=tmp_path / "state")
        assert await hook.run(payloads.stop()) == ClaudeExitCode.SUCCESS


class TestFileChecksStopHook:
    def test_it_keeps_its_own_counter_and_name(self) -> None:
        assert FileChecksStopHook.identify() == "file-checks"
        assert FileChecksStopHook.title() == "File check"

    def test_it_runs_the_dto_validator_and_action_checks(self) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_file_checks_hook", **_CONFIGURED}
        )
        assert isinstance(hook, FileChecksStopHook)
        assert isinstance(hook.checker, CheckSuite)
        dto_suite, actions = hook.checker.checkers
        assert isinstance(dto_suite, CheckSuite)
        assert [type(checker) for checker in dto_suite.checkers] == [
            DtoMethodChecker,
            ValidatorChecker,
            ReturnNarrowingChecker,
            ParameterWideningChecker,
        ]
        assert isinstance(actions, BrandedReviewChecker)
        _assert_configured(actions.classifier)


_CONFIGURED = {
    "classifier": {
        "type": "luna",
        "model": "gpt-6-luna",
        "api_key": "secret",  # pragma: allowlist secret
    },
    "cache": {"type": "mysql", "connector": {"host": "db.example"}},
}


def _assert_configured(classifier: object) -> None:
    assert isinstance(classifier, LunaClassifier)
    assert classifier.model == "gpt-6-luna"
    assert isinstance(classifier.cache, MysqlCache)
    assert classifier.cache.connector.host == "db.example"


class TestConfiguredFromHookArguments:
    def test_the_dto_checks_of_a_stop_hook_use_the_configured_classifier(
        self,
    ) -> None:
        hook = HookFactory().create_hook({"type": "stop_dto_hook", **_CONFIGURED})
        assert isinstance(hook, DtoStopHook)
        assert isinstance(hook.checker, CheckSuite)
        checkers = hook.checker.checkers
        assert [type(checker) for checker in checkers] == [
            DtoMethodChecker,
            ValidatorChecker,
            ReturnNarrowingChecker,
            ParameterWideningChecker,
        ]
        for checker in checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            _assert_configured(checker.classifier)

    def test_the_dto_checks_before_an_edit_use_the_configured_classifier(self) -> None:
        hook = HookFactory().create_hook({"type": "pre_edit_dto_hook", **_CONFIGURED})
        assert isinstance(hook, PreEditDtoHook)
        assert isinstance(hook.checker, CheckSuite)
        for checker in hook.checker.checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            _assert_configured(checker.classifier)

    def test_the_branded_action_check_uses_the_configured_classifier(self) -> None:
        hook = HookFactory().create_hook(
            {"type": "stop_branded_actions_hook", **_CONFIGURED}
        )
        assert isinstance(hook, TypeguardActionsStopHook)
        _assert_configured(hook.checker.classifier)

    def test_file_checks_share_a_namespace_and_method_checks_have_their_own(
        self,
    ) -> None:
        hook = HookFactory().create_hook({"type": "stop_dto_hook", **_CONFIGURED})
        assert isinstance(hook, DtoStopHook)
        assert isinstance(hook.checker, CheckSuite)
        namespaces: list[str] = []
        for checker in hook.checker.checkers:
            assert isinstance(
                checker,
                DtoMethodChecker
                | ValidatorChecker
                | ReturnNarrowingChecker
                | ParameterWideningChecker,
            )
            classifier = checker.classifier
            assert isinstance(classifier, LunaClassifier)
            cache = classifier.cache
            assert isinstance(cache, MysqlCache)
            namespaces.append(cache.namespace)
        assert namespaces == [
            "FileCriteria",
            "FileCriteria",
            "ReturnNarrowingVerdicts",
            "ParameterWideningVerdicts",
        ]

    def test_nothing_configured_keeps_jev_and_sqlite(self) -> None:
        hook = HookFactory().create_hook({"type": "stop_branded_actions_hook"})
        assert isinstance(hook, TypeguardActionsStopHook)
        assert isinstance(hook.checker.classifier, JevClassifier)
        assert isinstance(hook.checker.classifier.cache, SqliteCache)

    def test_a_classifier_that_cannot_be_built_is_a_configuration_error(self) -> None:
        with pytest.raises(
            ValidationError, match="validation error for LunaClassifier"
        ):
            HookFactory().create_hook(
                {
                    "type": "stop_dto_hook",
                    "classifier": {"type": "luna", "unknown": "x"},
                }
            )

    def test_an_invalid_classifier_argument_is_a_configuration_error(self) -> None:
        with pytest.raises(ValueError, match="gemini"):
            HookFactory().create_hook(
                {"type": "stop_dto_hook", "classifier": {"type": "gemini"}}
            )
