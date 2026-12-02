from types import SimpleNamespace
from unittest.mock import patch

import pytest
from action_report import ActionReport
from action_verdict import ActionVerdict
from branded_jev_review import BrandedJevReview
from jev_failure import JevFailure
from typesafe_sdk import ChoiceAnswer, TypeSafeClient, TypeSafeError


def _report(name: str) -> ActionReport:
    return ActionReport(label="a.py", name=name, line=1, source=f"class {name}: ...")


def _answer(verdict: ActionVerdict) -> ChoiceAnswer:
    return ChoiceAnswer(
        choice=verdict, confidence=1.0, probabilities={verdict: 1.0}
    )


def _patched(**kwargs: object):  # noqa: ANN201
    return patch.object(
        TypeSafeClient, TypeSafeClient.system_one.__name__, autospec=True, **kwargs
    )


@pytest.fixture(autouse=True)
def api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")


class TestBrandedJevReviewClassify:
    @staticmethod
    def test_answers_are_returned_in_entry_order() -> None:
        response = SimpleNamespace(
            answers={
                "item_0": _answer(ActionVerdict.sound),
                "item_1": _answer(ActionVerdict.unbranded),
            }
        )
        with _patched(return_value=response):
            verdicts = BrandedJevReview.classify((_report("One"), _report("Two")))
        assert verdicts == (ActionVerdict.sound, ActionVerdict.unbranded)

    @staticmethod
    def test_one_call_carries_every_action_source_and_all_criteria() -> None:
        response = SimpleNamespace(
            answers={
                "item_0": _answer(ActionVerdict.sound),
                "item_1": _answer(ActionVerdict.sound),
            }
        )
        with _patched(return_value=response) as system_one:
            BrandedJevReview.classify((_report("One"), _report("Two")))
        assert system_one.call_count == 1
        kwargs = system_one.call_args.kwargs
        assert kwargs["state"] == {
            "item_0": "class One: ...",
            "item_1": "class Two: ...",
        }
        question = kwargs["questions"]["item_1"]
        assert "`item_1`" in question.instructions
        assert set(question.criteria) == set(ActionVerdict)

    @staticmethod
    def test_missing_answer_is_none() -> None:
        with _patched(return_value=SimpleNamespace(answers={})):
            assert BrandedJevReview.classify((_report("One"),)) == (None,)

    @staticmethod
    def test_non_choice_answer_is_none() -> None:
        response = SimpleNamespace(answers={"item_0": "sound"})
        with _patched(return_value=response):
            assert BrandedJevReview.classify((_report("One"),)) == (None,)

    @staticmethod
    def test_sdk_error_becomes_failure() -> None:
        with _patched(side_effect=TypeSafeError("boom")):
            result = BrandedJevReview.classify((_report("One"),))
        assert result == JevFailure(reason="boom")
