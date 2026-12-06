import pytest

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.hooks.stop_typeguard_actions._action_rule import ActionRule
from agentic_hooks.hooks.stop_typeguard_actions._action_verdicts import (
    ActionCriteria,
    ActionVerdicts,
)
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests.fakes import FakeClassifier

_GOOD = (
    "class _SchedulableAccount(AccountProtocol):\n    __: Never\n\n"
    "class _Schedule(Action[_SchedulableAccount]):\n"
    "    def can_be_performed(self, account: AccountProtocol)"
    " -> TypeGuard[_SchedulableAccount]:\n        return True\n"
    "    def perform(self, account: _SchedulableAccount)"
    " -> AccountProtocol:\n        return account\n"
)
_FILE = SourceFile("actions.py", _GOOD)
_UNBRANDED = SourceFile(
    "actions.py",
    "class _Schedule(Action[Account]):\n"
    "    def can_be_performed(self, account: Account) -> TypeGuard[Account]:\n"
    "        return account.ready\n"
    "    def perform(self, account: Account) -> Account:\n"
    "        return account\n",
)
_NO_ACTION = SourceFile("plain.py", "class Resources:\n    wood: int\n")


def _verdicts(
    redundant: float = 0.0, incomplete: float = 0.0, unbranded: float = 0.0
) -> ActionVerdicts:
    return ActionVerdicts(
        redundant_check=redundant, incomplete_check=incomplete, unbranded=unbranded
    )


def _checker(verdicts: ActionVerdicts) -> BrandedReviewChecker:
    return BrandedReviewChecker(classifier=FakeClassifier(verdicts))


async def test_a_sound_action_passes() -> None:
    assert await _checker(_verdicts()).check((_FILE,)) == ""


async def test_files_without_actions_never_reach_the_classifier() -> None:
    classifier = FakeClassifier(_verdicts(1, 1, 1))
    checker = BrandedReviewChecker(classifier=classifier)
    assert await checker.check((_NO_ACTION,)) == ""
    assert classifier.seen == []


async def test_the_classifier_is_asked_about_the_action_and_its_brand() -> None:
    classifier = FakeClassifier(_verdicts())
    await BrandedReviewChecker(classifier=classifier).check((_FILE,))
    assert (
        "Is there a problem with how perform relies on that check?"
        in (classifier.instructions[0])
    )
    assert "class _SchedulableAccount" in classifier.seen[0].source


async def test_a_redundant_check_is_reported() -> None:
    message = await _checker(_verdicts(redundant=0.9)).check((_FILE,))
    assert message.startswith(
        "Blocked: these actions break the branded type guard pattern"
    )
    assert "actions.py:4 _Schedule: perform re-checks" in message
    assert "branded-typeguard-actions" in message


async def test_an_incomplete_check_is_reported() -> None:
    message = await _checker(_verdicts(incomplete=0.9)).check((_FILE,))
    assert "move that check into can_be_performed" in message


async def test_an_unbranded_guard_is_reported() -> None:
    message = await _checker(_verdicts(unbranded=0.9)).check((_UNBRANDED,))
    assert "narrow to a private brand" in message


@pytest.mark.parametrize(
    "source",
    [
        _GOOD.replace("return True", "return account.ready"),
        "_Ready = NewType('_Ready', Account)\n"
        + _UNBRANDED.source.replace("TypeGuard[Account]", "TypeGuard[_Ready]").replace(
            "account: Account) -> Account:", "account: _Ready) -> Account:"
        ),
        _UNBRANDED.source.replace("return account.ready", "return True"),
        _UNBRANDED.source.replace(
            "return account.ready", '"""No precondition."""\n        return True'
        ),
    ],
    ids=["never-member", "new-type", "no-check", "documented-no-check"],
)
async def test_an_unbranded_answer_the_code_disproves_is_ignored(source: str) -> None:
    file = SourceFile("actions.py", source)
    assert await _checker(_verdicts(unbranded=0.9)).check((file,)) == ""


async def test_verdicts_below_their_thresholds_pass() -> None:
    assert await _checker(_verdicts(0.4, 0.4, 0.4)).check((_FILE,)) == ""


async def test_the_threshold_itself_is_flagged() -> None:
    assert await _checker(_verdicts(incomplete=0.5)).check((_FILE,)) != ""


async def test_only_the_first_verdict_over_its_threshold_is_reported() -> None:
    message = await _checker(_verdicts(1, 1, 1)).check((_FILE,))
    assert message.count("_Schedule:") == 1
    assert "perform relies on something can_be_performed does not check" in message


async def test_redundant_outranks_unbranded() -> None:
    message = await _checker(_verdicts(redundant=0.9, unbranded=0.9)).check((_FILE,))
    assert "re-checks or falls back" in message
    assert "narrow to a private brand" not in message


async def test_each_rule_has_its_own_threshold() -> None:
    checker = BrandedReviewChecker(
        classifier=FakeClassifier(_verdicts(incomplete=0.6, unbranded=0.6)),
        incomplete_check=ActionRule(line="incomplete", threshold=0.9),
        unbranded=ActionRule(line="unbranded", threshold=0.6),
    )
    message = await checker.check((_UNBRANDED,))
    assert message.endswith("_Schedule: unbranded\n")


async def test_mechanical_problems_are_reported_with_the_verdict() -> None:
    source = _FILE.source.replace("TypeGuard", "TypeIs")
    checker = _checker(_verdicts(redundant=0.9))
    message = await checker.check((SourceFile("actions.py", source),))
    assert "_Schedule: can_be_performed returns TypeIs" in message
    assert "_Schedule: perform re-checks" in message


async def test_mechanical_problems_are_reported_without_a_verdict() -> None:
    source = _FILE.source.replace("TypeGuard", "TypeIs")
    message = await _checker(_verdicts()).check((SourceFile("actions.py", source),))
    assert message.count("\n  ") == 1
    assert "can_be_performed returns TypeIs" in message


async def test_a_classifier_failure_fails_closed() -> None:
    checker = BrandedReviewChecker(
        classifier=FakeClassifier(ClassificationFailure(reason="Jev is down"))
    )
    message = await checker.check((_FILE,))
    assert "(Jev is down)" in message
    assert "branded type guard pattern check" in message
    assert "fails closed" in message


def test_the_default_classifier_is_jev_with_a_cache() -> None:
    classifier = BrandedReviewChecker().classifier
    assert isinstance(classifier, JevClassifier)
    assert isinstance(classifier.cache, SqliteCache)
    assert classifier.cache.namespace.startswith("ActionCriteria:")


def test_action_verdicts_are_three_independent_probabilities() -> None:
    assert list(ActionVerdicts.model_fields) == [
        "redundant_check",
        "incomplete_check",
        "unbranded",
    ]
    assert ActionCriteria().get_model() is ActionVerdicts
    assert _verdicts(1, 1, 1).unbranded == 1
