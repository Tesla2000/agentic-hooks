import subprocess
from pathlib import Path

import pytest

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks.name_check import NameCheckSuite
from agentic_hooks.hooks.name_check._method_name_criteria import MethodNameCriteria
from agentic_hooks.hooks.name_check._name_finder import NameFinder
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._name_kind_checker import NameKindChecker
from agentic_hooks.hooks.pre_edit_names import PreEditNameHook
from agentic_hooks.hooks.stop_names import StopNameHook
from tests.fakes import FakeClassifier
from tests.payloads import stop, write

_SOURCE = """
class Village:
    model_config: ClassVar[int] = 1
    level: int
    a, b = 1, 2

    def __init__(self): ...

    @property
    def name(self): ...

    @name.setter
    def name(self, value): ...

    def _total(self): ...

    async def get_level(self): ...
"""


def _verdict(not_verb: float) -> object:
    return MethodNameCriteria().get_model().model_validate({"not_verb": not_verb})


def _checker(classifier: FakeClassifier) -> NameKindChecker:
    return NameKindChecker(
        kind=NameKind.method,
        instruction="q",
        model_provider=MethodNameCriteria(),
        classifier=classifier,
    )


def _files(source: str = _SOURCE) -> tuple[SourceFile, ...]:
    return (SourceFile(label="a.py", source=source),)


def test_names_are_split_by_kind() -> None:
    reports = NameFinder().reports(_files()[0])
    assert {(r.kind, r.name) for r in reports} == {
        (NameKind.class_, "Village"),
        (NameKind.attribute, "level"),
        (NameKind.attribute, "name"),
        (NameKind.method, "total"),
        (NameKind.method, "get_level"),
    }
    total = next(r for r in reports if r.name == "total")
    assert total.source == "class Village; method name `total`"
    village = next(r for r in reports if r.kind is NameKind.class_)
    assert village.source == "class name `Village`"
    assert village.qualified_name == "Village"


def test_unparsable_source_has_no_names() -> None:
    assert NameFinder().reports(_files("class (")[0]) == ()


async def test_a_wrong_name_is_reported() -> None:
    classifier = FakeClassifier(
        lambda file: _verdict(1.0 if "name `total`" in file.source else 0.0)
    )
    message = await _checker(classifier).check(_files())
    assert "a.py:15 Village.total: not_verb" in message
    assert "get_level:" not in message


async def test_sound_names_pass() -> None:
    assert await _checker(FakeClassifier(_verdict(0.0))).check(_files()) == ""


async def test_a_file_without_names_is_not_asked_about() -> None:
    classifier = FakeClassifier(_verdict(1.0))
    assert await _checker(classifier).check(_files("x = 1")) == ""
    assert classifier.seen == []


async def test_a_classifier_failure_blocks() -> None:
    classifier = FakeClassifier(ClassificationFailure(reason="down"))
    assert "(down)" in await _checker(classifier).check(_files())


async def test_the_suite_checks_both_kinds_without_names() -> None:
    assert await NameCheckSuite().check(_files("x = 1")) == ""


@pytest.fixture
def repository(isolated_environment: Path) -> Path:
    subprocess.run(("git", "init", "-q"), cwd=isolated_environment, check=True)
    return isolated_environment


@pytest.mark.parametrize(
    ("probability", "expected"),
    [(0.0, ClaudeExitCode.SUCCESS), (1.0, ClaudeExitCode.BLOCKING_ERROR)],
)
async def test_the_stop_gate_follows_the_check(
    repository: Path, probability: float, expected: ClaudeExitCode
) -> None:
    (repository / "a.py").write_text(_SOURCE)
    hook = StopNameHook(checker=_checker(FakeClassifier(_verdict(probability))))
    assert await hook.run(stop()) == expected


async def test_the_edit_hook_blocks_a_wrong_name(isolated_environment: Path) -> None:
    hook = PreEditNameHook(checker=_checker(FakeClassifier(_verdict(1.0))))
    payload = write(isolated_environment / "a.py", _SOURCE)
    assert await hook.run(payload) == ClaudeExitCode.BLOCKING_ERROR


def test_the_stop_gate_names_itself() -> None:
    assert (StopNameHook.gate_name(), StopNameHook.title()) == ("names", "Name check")
