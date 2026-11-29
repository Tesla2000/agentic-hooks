from typing import NamedTuple
from unittest.mock import patch

import pytest
from class_kind import ClassKind
from jev_classifier import JevClassifier
from jev_failure import JevFailure
from typesafe_sdk import ChoiceAnswer, TypeSafeClient


class TestJevClassifierResolved:
    @staticmethod
    def test_all_answers_valid_returns_kinds_in_order() -> None:
        kinds = JevClassifier._resolved(
            ("class_0", "class_1"), (ClassKind.data, ClassKind.service)
        )
        assert kinds == (ClassKind.data, ClassKind.service)

    @staticmethod
    def test_missing_answer_is_a_failure_naming_the_class() -> None:
        failure = JevClassifier._resolved(
            ("class_0", "class_1"), (ClassKind.data, None)
        )
        assert isinstance(failure, JevFailure)
        assert "class_1" in failure.reason
        assert "class_0" not in failure.reason


class TestJevClassifierKind:
    @staticmethod
    def test_unknown_answer_object_is_not_a_kind() -> None:
        assert JevClassifier._kind(object()) is None

    @staticmethod
    def test_none_is_not_a_kind() -> None:
        assert JevClassifier._kind(None) is None


class TestJevClassifierWithoutKey:
    @staticmethod
    def test_missing_api_key_is_returned_as_failure(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
        result = JevClassifier.classify(("class A: pass",))
        assert isinstance(result, JevFailure)
        assert "API key" in result.reason


class _Response(NamedTuple):
    answers: dict[str, ChoiceAnswer]


def _answer(choice: str) -> ChoiceAnswer:
    return ChoiceAnswer(
        choice=choice,
        confidence=1.0,
        probabilities={choice: 1.0},
    )


class TestJevClassifierWithAnswers:
    @staticmethod
    def test_data_answer_is_classified_as_data(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
        response = _Response(answers={"class_0": _answer("data")})
        with patch.object(
            TypeSafeClient,
            TypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ):
            result = JevClassifier.classify(("class A: pass",))
        assert result == (ClassKind.data,)

    @staticmethod
    def test_unknown_choice_is_a_failure(
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
        response = _Response(answers={"class_0": _answer("maybe")})
        with patch.object(
            TypeSafeClient,
            TypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ):
            result = JevClassifier.classify(("class A: pass",))
        assert isinstance(result, JevFailure)
        assert "class_0" in result.reason
