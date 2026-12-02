import sqlite3
from pathlib import Path
from unittest.mock import patch

from cache_connector import CacheConnector
from check_cache import CheckCache
from jev_failure import JevFailure
from name_jev_review import NameJevReview
from name_review_checker import NameReviewChecker
from name_verdict import NameVerdict
from review_entry import ReviewFile

_SOURCE = "class A:\n    level: int\n    def total(self): ...\n"


def _checker(path: Path | None = None) -> NameReviewChecker:
    connection = CacheConnector.connect(path or Path(":memory:"))
    assert isinstance(connection, sqlite3.Connection)
    return NameReviewChecker(cache=CheckCache(connection=connection))


def _classify(*verdicts: NameVerdict):  # noqa: ANN202
    return patch.object(
        NameJevReview, NameJevReview.classify.__name__, return_value=verdicts
    )


def _files() -> tuple[ReviewFile, ...]:
    return (ReviewFile(label="a.py", source=_SOURCE),)


class TestNameReviewChecker:
    @staticmethod
    def test_sound_names_pass() -> None:
        with _classify(NameVerdict.sound, NameVerdict.sound):
            assert _checker().check(_files()) == ""

    @staticmethod
    def test_not_verb_method_is_blocked_by_name() -> None:
        with _classify(NameVerdict.sound, NameVerdict.not_verb):
            message = _checker().check(_files())
        assert "a.py:3 A.total" in message
        assert "not verb-based" in message

    @staticmethod
    def test_verdict_of_the_wrong_kind_fails_closed() -> None:
        with _classify(NameVerdict.sound, NameVerdict.not_noun):
            message = _checker().check(_files())
        assert "fails closed" in message

    @staticmethod
    def test_jev_failure_fails_closed() -> None:
        with patch.object(
            NameJevReview,
            NameJevReview.classify.__name__,
            return_value=JevFailure(reason="down"),
        ):
            assert "down" in _checker().check(_files())

    @staticmethod
    def test_second_run_uses_cache(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "c.sqlite3")
        with _classify(NameVerdict.sound, NameVerdict.sound) as classify:
            checker.check(_files())
            checker.check(_files())
        assert classify.call_count == 1

    @staticmethod
    def test_file_without_classes_never_calls_jev() -> None:
        with _classify() as classify:
            result = _checker().check(
                (ReviewFile(label="a.py", source="x = 1\n"),)
            )
        assert result == ""
        assert classify.call_count == 0
