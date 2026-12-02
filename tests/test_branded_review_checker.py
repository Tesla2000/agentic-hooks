import sqlite3
from pathlib import Path
from unittest.mock import patch

from action_verdict import ActionVerdict
from branded_jev_review import BrandedJevReview
from branded_review_checker import BrandedReviewChecker
from cache_connector import CacheConnector
from check_cache import CheckCache
from jev_failure import JevFailure
from review_entry import ReviewFile

_GOOD = (
    "class _SchedulableAccount(AccountProtocol):\n    __: Never\n\n"
    "class _Schedule(Action[_SchedulableAccount]):\n"
    "    def can_be_performed(self, account: AccountProtocol)"
    " -> TypeGuard[_SchedulableAccount]:\n        return True\n"
    "    def perform(self, account: _SchedulableAccount)"
    " -> AccountProtocol:\n        return account\n"
)
_BAD_GUARD = _GOOD.replace("TypeGuard", "TypeIs")
_NO_ACTION = "class Resources:\n    wood: int\n"


def _checker(path: Path | None = None) -> BrandedReviewChecker:
    if path is None:
        return BrandedReviewChecker(cache=CheckCache(connection=None))
    connection = CacheConnector.connect(path)
    assert isinstance(connection, sqlite3.Connection)
    return BrandedReviewChecker(cache=CheckCache(connection=connection))


def _files(source: str) -> tuple[ReviewFile, ...]:
    return (ReviewFile(label="actions.py", source=source),)


def _patched(answers: object):  # noqa: ANN201
    return patch.object(
        BrandedJevReview,
        BrandedJevReview.classify.__name__,
        autospec=True,
        return_value=answers,
    )


class TestBrandedVerdicts:
    @staticmethod
    def test_sound_action_passes() -> None:
        with _patched((ActionVerdict.sound,)):
            assert _checker().check(_files(_GOOD)) == ""

    @staticmethod
    def test_file_without_actions_never_calls_jev() -> None:
        with _patched(()) as classify:
            assert _checker().check(_files(_NO_ACTION)) == ""
        classify.assert_not_called()

    @staticmethod
    def test_unparsable_file_is_ignored() -> None:
        with _patched(()) as classify:
            assert _checker().check(_files("def (:\n")) == ""
        classify.assert_not_called()

    @staticmethod
    def test_redundant_check_is_reported() -> None:
        with _patched((ActionVerdict.redundant_check,)):
            message = _checker().check(_files(_GOOD))
        assert "actions.py:4 _Schedule: perform re-checks" in message
        assert "branded-typeguard-actions" in message

    @staticmethod
    def test_incomplete_check_is_reported() -> None:
        with _patched((ActionVerdict.incomplete_check,)):
            message = _checker().check(_files(_GOOD))
        assert "move that check into can_be_performed" in message

    @staticmethod
    def test_unbranded_is_reported() -> None:
        with _patched((ActionVerdict.unbranded,)):
            message = _checker().check(_files(_GOOD))
        assert "narrow to a private brand" in message

    @staticmethod
    def test_mechanical_problem_is_reported_even_when_sound() -> None:
        with _patched((ActionVerdict.sound,)):
            message = _checker().check(_files(_BAD_GUARD))
        assert "actions.py:4 _Schedule: can_be_performed returns TypeIs" in message

    @staticmethod
    def test_mechanical_and_jev_reasons_are_both_listed() -> None:
        with _patched((ActionVerdict.unbranded,)):
            message = _checker().check(_files(_BAD_GUARD))
        assert message.count("actions.py:4 _Schedule:") == 2


class TestBrandedFailures:
    @staticmethod
    def test_jev_failure_blocks_closed() -> None:
        with _patched(JevFailure(reason="no key")):
            message = _checker().check(_files(_GOOD))
        assert "could not get a usable answer from Jev" in message
        assert "no key" in message

    @staticmethod
    def test_missing_answer_blocks_closed() -> None:
        with _patched((None,)):
            message = _checker().check(_files(_GOOD))
        assert "no valid answer for every action" in message

    @staticmethod
    def test_unknown_verdict_blocks_closed() -> None:
        with _patched(("maybe",)):
            message = _checker().check(_files(_GOOD))
        assert "no valid answer for every action" in message


class TestBrandedCache:
    @staticmethod
    def test_verdict_is_cached_for_unchanged_source(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "cache.sqlite3")
        with _patched((ActionVerdict.redundant_check,)) as classify:
            first = checker.check(_files(_GOOD))
            second = checker.check(_files(_GOOD))
        assert first == second
        assert classify.call_count == 1

    @staticmethod
    def test_changed_source_asks_jev_again(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "cache.sqlite3")
        with _patched((ActionVerdict.sound,)) as classify:
            checker.check(_files(_GOOD))
            checker.check(_files(_GOOD.replace("return True", "return False")))
        assert classify.call_count == 2

    @staticmethod
    def test_failed_answers_are_not_cached(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "cache.sqlite3")
        with _patched(JevFailure(reason="down")):
            checker.check(_files(_GOOD))
        with _patched((ActionVerdict.sound,)) as classify:
            assert checker.check(_files(_GOOD)) == ""
        assert classify.call_count == 1

    @staticmethod
    def test_corrupt_cache_value_is_ignored(tmp_path: Path) -> None:
        path = tmp_path / "cache.sqlite3"
        checker = _checker(path)
        with _patched((ActionVerdict.sound,)):
            checker.check(_files(_GOOD))
        connection = sqlite3.connect(path)
        connection.execute("UPDATE checks SET value = 'garbage'")
        connection.commit()
        connection.close()
        with _patched((ActionVerdict.sound,)) as classify:
            checker.check(_files(_GOOD))
        assert classify.call_count == 1
