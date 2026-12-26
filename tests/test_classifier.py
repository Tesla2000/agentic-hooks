import asyncio
from typing import ClassVar

import pytest
from pydantic import BaseModel

from agentic_hooks.classifier import (
    ClassificationFailure,
    Classifier,
    ClassifierProtocol,
    SourceFile,
)
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import MemoryCache

_FILE = SourceFile(label="a.py", source="class A: ...")


class _Verdict(BaseModel):
    score: float


class _Provider(ModelProvider[_Verdict]):
    def get_model(self) -> type[_Verdict]:
        return _Verdict


class _ByLength(Classifier[_Verdict]):
    """Scores a file by its length, and fails on the file called ``bad``."""

    asked: ClassVar[list[str]] = []

    async def _ask(
        self, file: SourceFile, instruction: str
    ) -> _Verdict | ClassificationFailure:
        self.asked.append(file.label)
        if file.label == "bad":
            return ClassificationFailure(reason=f"cannot read {file.label}")
        await asyncio.sleep(0.01 if file.label == "slow" else 0)
        return _Verdict(score=len(file.source))


def _classifier(cache: MemoryCache | None = None) -> _ByLength:
    _ByLength.asked.clear()
    return _ByLength(
        model_provider=_Provider(),
        cache=cache or MemoryCache(model_provider=_Provider()),
    )


async def test_classify_all_keeps_the_order_of_the_files() -> None:
    files = (SourceFile("slow", "aaa"), SourceFile("fast", "a"))
    assert await _classifier().classify_all(files, "q") == (
        _Verdict(score=3),
        _Verdict(score=1),
    )


async def test_classify_all_of_nothing_is_empty() -> None:
    assert await _classifier().classify_all((), "q") == ()


async def test_classify_all_returns_the_first_failure() -> None:
    files = (SourceFile("ok", "a"), SourceFile("bad", "b"), SourceFile("bad", "c"))
    result = await _classifier().classify_all(files, "q")
    assert result == ClassificationFailure(reason="cannot read bad")


async def test_a_verdict_is_cached_and_not_asked_twice() -> None:
    classifier = _classifier()
    first = await classifier.classify(_FILE, "q")
    second = await classifier.classify(_FILE, "q")
    assert first == second == _Verdict(score=len(_FILE.source))
    assert _ByLength.asked == ["a.py"]


async def test_a_cached_entry_that_no_longer_fits_the_model_is_asked_again() -> None:
    cache = MemoryCache(
        model_provider=_Provider(), values={_FILE.source: '{"old_field": 1}'}
    )
    verdict = await _classifier(cache).classify(_FILE, "q")
    assert verdict == _Verdict(score=len(_FILE.source))
    assert _ByLength.asked == ["a.py"]
    assert cache.values[_FILE.source] == verdict.model_dump_json()


async def test_a_cache_that_cannot_be_read_is_a_failure() -> None:
    cache = MemoryCache(
        model_provider=_Provider(), read_failure=CacheFailure(reason="disk gone")
    )
    result = await _classifier(cache).classify(_FILE, "q")
    assert result == ClassificationFailure(reason="cache: disk gone")
    assert _ByLength.asked == []


async def test_a_cache_that_cannot_be_written_is_a_failure() -> None:
    cache = MemoryCache(
        model_provider=_Provider(), write_failure=CacheFailure(reason="read-only")
    )
    result = await _classifier(cache).classify(_FILE, "q")
    assert result == ClassificationFailure(reason="cache: read-only")


async def test_a_failure_is_not_cached() -> None:
    cache = MemoryCache(model_provider=_Provider())
    await _classifier(cache).classify(SourceFile("bad", "b"), "q")
    assert cache.values == {}


def test_a_classifier_is_what_checkers_need() -> None:
    assert isinstance(_classifier(), ClassifierProtocol)


def test_an_object_without_the_methods_is_not() -> None:
    assert not isinstance(object(), ClassifierProtocol)


def test_a_classifier_that_does_not_say_how_to_ask_cannot_be_built() -> None:
    with pytest.raises(TypeError):
        Classifier(
            model_provider=_Provider(), cache=MemoryCache(model_provider=_Provider())
        )
