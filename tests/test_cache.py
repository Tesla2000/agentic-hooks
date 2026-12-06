from pydantic import BaseModel

from agentic_hooks.classifier import SourceFile
from agentic_hooks.classifier.cache import CacheFailure
from agentic_hooks.classifier.model_provider import ModelProvider
from tests.fakes import MemoryCache

_FILE = SourceFile(label="a.py", source="class A: ...")


class _Value(BaseModel):
    score: float


class _Provider(ModelProvider[_Value]):
    def get_model(self) -> type[_Value]:
        return _Value


def _cache(**arguments: object) -> MemoryCache[_Value]:
    return MemoryCache(model_provider=_Provider(), **arguments)


def test_a_value_comes_back_as_the_model_it_was_put_in_as() -> None:
    cache = _cache()
    assert cache.put(_FILE, _Value(score=0.25)) is None
    assert cache.get(_FILE) == _Value(score=0.25)


def test_a_value_is_stored_as_json() -> None:
    cache = _cache()
    cache.put(_FILE, _Value(score=0.25))
    assert cache.values == {_FILE.source: '{"score":0.25}'}


def test_an_unknown_file_is_a_miss() -> None:
    assert _cache().get(_FILE) is None


def test_a_stored_entry_that_no_longer_fits_the_model_is_a_miss() -> None:
    cache = _cache(values={_FILE.source: '{"old_field": 1}'})
    assert cache.get(_FILE) is None


def test_a_stored_entry_that_is_not_json_is_a_miss() -> None:
    cache = _cache(values={_FILE.source: "not json"})
    assert cache.get(_FILE) is None


def test_a_failed_read_is_returned_not_raised() -> None:
    failure = CacheFailure(reason="disk gone")
    assert _cache(read_failure=failure).get(_FILE) == failure


def test_a_failed_write_is_returned_not_raised() -> None:
    failure = CacheFailure(reason="read-only")
    assert _cache(write_failure=failure).put(_FILE, _Value(score=1)) == failure
