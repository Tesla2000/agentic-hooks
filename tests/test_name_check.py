import subprocess
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from typesafe_sdk import (
    AsyncTypeSafeClient,
    NoulAnswer,
    SystemOneResponse,
    TypeSafeError,
    Usage,
)

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.claude_exit_code import ClaudeExitCode
from agentic_hooks.hooks.name_check import NameChecker
from agentic_hooks.hooks.name_check._name_checker import NAME_INSTRUCTION
from agentic_hooks.hooks.name_check._name_finder import NameFinder
from agentic_hooks.hooks.name_check._name_form import NameForm
from agentic_hooks.hooks.name_check._name_form_provider import NameFormProvider
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._wordnet_index import WordNetIndex
from agentic_hooks.hooks.pre_edit_names import PreEditNameHook
from agentic_hooks.hooks.stop_names import StopNameHook
from tests.fakes import MemoryCache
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


_VERBS = {"get_level", "total"}


def _files(source: str = _SOURCE) -> tuple[SourceFile, ...]:
    return (SourceFile(label="a.py", source=source),)


def _response(**verbs: float) -> SystemOneResponse:
    return SystemOneResponse(
        model="jev",
        usage=Usage(),
        answers={
            key: NoulAnswer(type="noul", noul=verb) for key, verb in verbs.items()
        },
    )


@pytest.fixture(autouse=True)
def without_dictionary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Points WordNet at an empty folder, so every name is left to Jev."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))


@pytest.fixture
def dictionary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A WordNet index that knows a few words."""
    wordnet = tmp_path / ".claude" / "cache" / "nltk_data" / "corpora" / "wordnet"
    wordnet.mkdir(parents=True)
    (wordnet / "index.noun").write_text(
        " license header\nchild n 1 0 00000005\nitem n 1 0 00000001\n"
        "schedule n 1 0 00000002\n"
    )
    (wordnet / "index.verb").write_text(
        " license header\nremain v 1 0 00000003\nschedule v 1 0 00000004\n"
    )
    (wordnet / "noun.exc").write_text("children child\n")
    (wordnet / "verb.exc").write_text("")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))


@pytest.mark.parametrize(
    ("name", "verb", "expected"),
    [
        ("schedule", True, True),
        ("schedule", False, True),
        ("items", True, False),
        ("items", False, True),
        ("children", False, True),
        ("remaining", True, False),
        ("qwx", True, None),
        ("get_level", True, None),
        ("BuildingQueue", False, None),
    ],
)
def test_the_dictionary_answers_for_single_words(
    dictionary: None, name: str, verb: bool, expected: bool | None
) -> None:
    assert WordNetIndex().classify(name, verb=verb) is expected


def test_a_missing_dictionary_answers_nothing() -> None:
    assert WordNetIndex().classify("schedule", verb=True) is None


async def test_a_known_word_is_not_sent_to_jev(
    dictionary: None, jev: AsyncMock
) -> None:
    source = "class schedule:\n    def items(self): ..."
    message = await NameChecker().check(_files(source))
    assert "schedule.items: method names must be verb-based" in message
    assert jev.await_count == 0


@pytest.fixture
def jev(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Answers verb for the names in ``_VERBS`` and noun for the rest."""

    async def answer(*args: object, **request: dict[str, str]) -> SystemOneResponse:
        return _response(verb=1.0 if request["state"]["file"] in _VERBS else 0.0)

    asked = AsyncMock(side_effect=answer)
    monkeypatch.setattr(AsyncTypeSafeClient, "system_one", asked)
    return asked


def _names(*names: str) -> tuple[SourceFile, ...]:
    return tuple(SourceFile(label="a.py", source=name) for name in names)


def _classifier(**cache: object) -> JevClassifier[NameForm]:
    provider = NameFormProvider()
    return JevClassifier[NameForm](
        model_provider=provider,
        cache=MemoryCache[NameForm](model_provider=provider, **cache),
    )


def test_names_are_split_by_kind() -> None:
    reports = NameFinder().find_reports(_files()[0])
    assert {(r.kind, r.qualified_name) for r in reports} == {
        (NameKind.class_, "Village"),
        (NameKind.attribute, "Village.level"),
        (NameKind.attribute, "Village.name"),
        (NameKind.method, "Village.total"),
        (NameKind.method, "Village.get_level"),
    }


def test_flags_and_pydantic_names_are_skipped() -> None:
    source = "class A:\n    is_ready: bool\n    def model_copy(self): ..."
    assert [r.name for r in NameFinder().find_reports(_files(source)[0])] == ["A"]


def test_pytest_test_methods_are_skipped() -> None:
    source = "class TestA:\n    def test_reports_three_methods(self): ..."
    assert [r.name for r in NameFinder().find_reports(_files(source)[0])] == ["TestA"]


def test_model_names_outside_pydantic_are_not_skipped() -> None:
    source = "class A:\n    def model_foo(self): ..."
    assert {r.name for r in NameFinder().find_reports(_files(source)[0])} == {
        "A",
        "model_foo",
    }


def test_unparsable_source_has_no_names() -> None:
    assert NameFinder().find_reports(_files("class (")[0]) == ()


async def test_a_noun_method_and_a_verb_class_are_reported(
    jev: AsyncMock, tmp_path: Path
) -> None:
    source = "class total:\n    def cost(self): ...\n    def get_level(self): ..."
    cache = {"type": "sqlite", "connector": {"path": str(tmp_path / "c.sqlite3")}}
    message = await NameChecker(cache_config=cache).check(_files(source))
    assert "total: class names must be noun-based" in message
    assert "total.cost: method names must be verb-based" in message
    assert "get_level:" not in message
    assert jev.await_count == 3


async def test_answers_are_cached(jev: AsyncMock) -> None:
    classifier = _classifier()
    form = NameForm(verb=0.0)
    assert await classifier.classify_all(_names("a"), NAME_INSTRUCTION) == (form,)
    assert await classifier.classify_all(_names("a"), NAME_INSTRUCTION) == (form,)
    assert jev.await_count == 1


async def test_a_repeated_name_is_asked_about_once(
    jev: AsyncMock, tmp_path: Path
) -> None:
    source = "class A:\n    level: int\nclass B:\n    level: int"
    cache = {"type": "sqlite", "connector": {"path": str(tmp_path / "c.sqlite3")}}
    assert await NameChecker(cache_config=cache).check(_files(source)) == ""
    assert jev.await_count == 3


@pytest.mark.parametrize("failing", ["read_failure", "write_failure"])
async def test_a_cache_failure_is_returned(jev: AsyncMock, failing: str) -> None:
    classifier = _classifier(**{failing: CacheFailure(reason="down")})
    result = await classifier.classify_all(_names("a"), NAME_INSTRUCTION)
    assert "cache: down" in str(result)


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (TypeSafeError("no key"), "no key"),
        (_response(), "no answer for: verb"),
        (_response(verb=2.0), "probabilities"),
    ],
)
async def test_an_unusable_answer_blocks(
    monkeypatch: pytest.MonkeyPatch, result: object, reason: str
) -> None:
    asked = AsyncMock(side_effect=[result])
    monkeypatch.setattr(AsyncTypeSafeClient, "system_one", asked)
    checker = NameChecker(classifier=_classifier())
    assert reason in await checker.check(_files("class A: ..."))


async def test_a_file_without_names_is_not_asked_about(jev: AsyncMock) -> None:
    assert await NameChecker().check(_files("x = 1")) == ""
    assert jev.await_count == 0


@pytest.mark.parametrize(
    ("verb", "blocked"), [(0.2, ["run"]), (0.41, []), (0.8, ["A"])]
)
async def test_an_ambiguous_name_passes_either_way(
    monkeypatch: pytest.MonkeyPatch, verb: float, blocked: list[str]
) -> None:
    asked = AsyncMock(return_value=_response(verb=verb))
    monkeypatch.setattr(AsyncTypeSafeClient, "system_one", asked)
    checker = NameChecker(classifier=_classifier())
    message = await checker.check(_files("class A:\n    def run(self): ..."))
    assert [n for n in ("A", "run") if f"{n}: " in message] == blocked


@pytest.fixture
def repository(isolated_environment: Path) -> Path:
    subprocess.run(("git", "init", "-q"), cwd=isolated_environment, check=True)
    return isolated_environment


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("class A: ...", ClaudeExitCode.SUCCESS),
        ("class total: ...", ClaudeExitCode.BLOCKING_ERROR),
    ],
)
async def test_the_hooks_follow_the_check(
    repository: Path,
    tmp_path: Path,
    jev: AsyncMock,
    source: str,
    expected: ClaudeExitCode,
) -> None:
    cache = {"type": "sqlite", "connector": {"path": str(tmp_path / "c.sqlite3")}}
    (repository / "a.py").write_text(source)
    assert await StopNameHook(cache=cache).run(stop()) == expected
    payload = write(repository / "b.py", source)
    assert await PreEditNameHook(cache=cache).run(payload) == expected


def test_the_stop_gate_names_itself() -> None:
    assert (StopNameHook.identifier, StopNameHook.title) == ("names", "Name check")


async def test_a_client_that_cannot_start_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY")
    assert "TYPESAFE" in str(
        await _classifier().classify_all(_names("a"), NAME_INSTRUCTION)
    )
