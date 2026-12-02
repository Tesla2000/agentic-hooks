import sqlite3
from pathlib import Path
from unittest.mock import patch

from cache_connector import CacheConnector
from check_cache import CheckCache
from class_kind import ClassKind
from jev_failure import JevFailure
from jev_review import JevReview
from review_checker import ReviewChecker
from review_entry import ReviewFile
from validator_verdict import ValidatorVerdict

_VALUE_HOLDER = (
    "class Resources:\n    wood: int\n\n"
    "    def total(self) -> int:\n        return self.wood\n"
)
_NO_METHODS = "class Resources:\n    wood: int\n"
_LITERAL_CHECK = (
    "from pydantic import BaseModel, model_validator\n"
    "\n"
    "class Order(BaseModel):\n"
    "    status: str\n"
    "\n"
    "    @model_validator(mode='after')\n"
    "    def check_status(self):\n"
    "        if self.status not in ('open', 'closed'):\n"
    "            raise ValueError('bad')\n"
    "        return self\n"
)
_MIXED = (
    "from pydantic import BaseModel, model_validator\n"
    "\n"
    "class Resources(BaseModel):\n"
    "    wood: int\n"
    "\n"
    "    def total(self) -> int:\n"
    "        return self.wood\n"
    "\n"
    "    @model_validator(mode='after')\n"
    "    def check_wood(self):\n"
    "        if self.wood < 0:\n"
    "            raise ValueError('negative')\n"
    "        return self\n"
)


def _checker(path: Path | None = None) -> ReviewChecker:
    if path is None:
        return ReviewChecker(cache=CheckCache(connection=None))
    connection = CacheConnector.connect(path)
    assert isinstance(connection, sqlite3.Connection)
    return ReviewChecker(cache=CheckCache(connection=connection))


def _files(source: str) -> tuple[ReviewFile, ...]:
    return (ReviewFile(label="models.py", source=source),)


def _patched(answers: object):  # noqa: ANN201
    return patch.object(
        JevReview,
        JevReview.classify.__name__,
        autospec=True,
        return_value=answers,
    )


class TestDtoVerdicts:
    @staticmethod
    def test_data_class_with_method_is_blocked() -> None:
        with _patched((ClassKind.data,)):
            message = _checker().check(_files(_VALUE_HOLDER))
        assert message.startswith("Blocked: Jev classified these classes")
        assert "models.py:1 Resources: total" in message

    @staticmethod
    def test_service_class_with_method_passes() -> None:
        with _patched((ClassKind.service,)):
            assert _checker().check(_files(_VALUE_HOLDER)) == ""

    @staticmethod
    def test_class_without_methods_never_asks_jev() -> None:
        with _patched((ClassKind.data,)) as classify:
            assert _checker().check(_files(_NO_METHODS)) == ""
        classify.assert_not_called()

    @staticmethod
    def test_syntax_error_never_asks_jev() -> None:
        with _patched((ClassKind.data,)) as classify:
            assert _checker().check(_files("def (")) == ""
        classify.assert_not_called()


class TestValidatorVerdicts:
    @staticmethod
    def test_validator_expressible_as_type_hints_is_blocked() -> None:
        with _patched((ValidatorVerdict.hints,)):
            message = _checker().check(_files(_LITERAL_CHECK))
        assert message.startswith("Blocked: Jev classified these @model_validator")
        assert "models.py:7 Order.check_status" in message

    @staticmethod
    def test_validator_needing_runtime_logic_passes() -> None:
        with _patched((ValidatorVerdict.runtime,)):
            assert _checker().check(_files(_LITERAL_CHECK)) == ""


class TestSingleCall:
    @staticmethod
    def test_dto_and_validator_are_answered_in_one_call() -> None:
        with _patched((ClassKind.data, ValidatorVerdict.runtime)) as classify:
            message = _checker().check(_files(_MIXED))
        classify.assert_called_once()
        assert "data classes" in message
        assert "expressible" not in message


class TestFailures:
    @staticmethod
    def test_jev_failure_blocks_and_says_it_fails_closed() -> None:
        with _patched(JevFailure(reason="no answer")):
            message = _checker().check(_files(_MIXED))
        assert message.startswith("Blocked: could not get a usable answer")
        assert "fails closed" in message

    @staticmethod
    def test_missing_answer_fails_closed() -> None:
        with _patched((None,)):
            message = _checker().check(_files(_LITERAL_CHECK))
        assert "no valid answer" in message


class TestCache:
    @staticmethod
    def test_cached_verdict_is_not_asked_again(tmp_path: Path) -> None:
        checker = _checker(tmp_path / "c.sqlite3")
        with _patched((ValidatorVerdict.runtime,)) as classify:
            checker.check(_files(_LITERAL_CHECK))
            assert checker.check(_files(_LITERAL_CHECK)) == ""
        classify.assert_called_once()
