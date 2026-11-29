import sqlite3
from pathlib import Path
from unittest.mock import patch

from cache_connector import CacheConnector
from check_cache import CheckCache
from class_kind import ClassKind
from dto_method_checker import DtoMethodChecker
from jev_classifier import JevClassifier
from jev_failure import JevFailure

_VALUE_HOLDER = """
class Resources:
    wood: int

    def total(self) -> int:
        return self.wood
"""
_NO_METHODS = "class Resources:\n    wood: int\n"


def _checker(path: Path | None = None) -> DtoMethodChecker:
    if path is None:
        return DtoMethodChecker(cache=CheckCache(connection=None))
    connection = CacheConnector.connect(path)
    assert isinstance(connection, sqlite3.Connection)
    return DtoMethodChecker(cache=CheckCache(connection=connection))


class TestDtoMethodCheckerVerdicts:
    @staticmethod
    def test_data_class_with_method_is_blocked() -> None:
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ):
            message = _checker().check("models.py", _VALUE_HOLDER)
        assert message.startswith("Blocked: Jev classified")
        assert "models.py:2 Resources: total" in message

    @staticmethod
    def test_service_class_with_method_passes() -> None:
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.service,),
        ):
            assert _checker().check("models.py", _VALUE_HOLDER) == ""

    @staticmethod
    def test_class_without_methods_never_asks_jev() -> None:
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ) as classify:
            assert _checker().check("models.py", _NO_METHODS) == ""
        classify.assert_not_called()

    @staticmethod
    def test_syntax_error_passes_without_asking_jev() -> None:
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ) as classify:
            assert _checker().check("broken.py", "def (") == ""
        classify.assert_not_called()

    @staticmethod
    def test_jev_failure_blocks_and_says_it_fails_closed() -> None:
        failure = JevFailure(reason="no answer")
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=failure,
        ):
            message = _checker().check("models.py", _VALUE_HOLDER)
        assert "could not get a usable answer from Jev" in message
        assert "no answer" in message
        assert "fails closed" in message


class TestDtoMethodCheckerCache:
    @staticmethod
    def test_class_verdict_is_cached_across_runs(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "c.sqlite3")
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.data,),
        ) as classify:
            first = checker.check("models.py", _VALUE_HOLDER)
            second = checker.check("models.py", _VALUE_HOLDER)
        assert first == second
        assert "Resources: total" in second
        assert classify.call_count == 1

    @staticmethod
    def test_clean_file_is_cached_and_skips_checks(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "c.sqlite3")
        with patch.object(
            JevClassifier,
            JevClassifier.classify.__name__,
            autospec=True,
            return_value=(ClassKind.service,),
        ) as classify:
            assert checker.check("models.py", _VALUE_HOLDER) == ""
            assert checker.check("models.py", _VALUE_HOLDER) == ""
        assert classify.call_count == 1
