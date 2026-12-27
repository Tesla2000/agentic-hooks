from unittest.mock import patch

from typesafe_sdk import AsyncTypeSafeClient, NoulAnswer, SystemOneResponse, Usage

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    PARAMETER_WIDENING_INSTRUCTION,
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_criteria import (
    ParameterWideningCriteria,
)
from agentic_hooks.hooks.dto_method_check._parameter_widening_verdicts import (
    ParameterWideningVerdicts,
)
from tests.fakes import FakeClassifier

_WIDENABLE = SourceFile(
    "m.py",
    "class C:\n    def total(self, items: list[int]) -> int:\n        return 1\n",
)
_METHOD = SourceFile("m.py", "def total(self, items: list[int]) -> int:\n    return 1")
_TWO_METHODS = SourceFile(
    "m.py",
    "class C:\n"
    "    def a(self, items: list[int]) -> int:\n        return len(items)\n"
    "    def b(self, n: int) -> int:\n        return n\n",
)
_PLAIN = SourceFile("p.py", "class Plain:\n    wood: int\n")


class TestParameterWideningCriteria:
    def test_the_model_is_the_parameter_widening_verdicts(self) -> None:
        assert ParameterWideningCriteria().get_model() is ParameterWideningVerdicts
        assert list(ParameterWideningVerdicts.model_fields) == ["widenable"]
        assert ParameterWideningVerdicts.model_fields["widenable"].description


class TestParameterWideningChecker:
    async def test_a_widenable_parameter_is_blocked_with_its_annotation(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=0.9))
        message = await ParameterWideningChecker(classifier=classifier).check(
            (_WIDENABLE,)
        )
        assert message == (
            "Blocked: Jev classified these methods as taking a concrete container "
            "that only needs an abstract type. Accept the abstract type instead "
            "(for example Iterable instead of list):\n"
            "  m.py:2 C.total (items: list[int])\n"
        )

    async def test_each_method_gets_its_own_verdict(self) -> None:
        classifier = FakeClassifier(
            lambda file: ParameterWideningVerdicts(
                widenable=1.0 if "items" in file.source else 0.0
            )
        )
        message = await ParameterWideningChecker(classifier=classifier).check(
            (_TWO_METHODS,)
        )
        assert "C.a (items: list[int])" in message
        assert "C.b" not in message

    async def test_each_method_is_asked_with_its_own_source(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=0.0))
        await ParameterWideningChecker(classifier=classifier).check((_WIDENABLE,))
        assert classifier.instructions == [PARAMETER_WIDENING_INSTRUCTION]
        assert classifier.seen == [_METHOD]

    async def test_a_parameter_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=0.49))
        checker = ParameterWideningChecker(classifier=classifier)
        assert await checker.check((_WIDENABLE,)) == ""

    async def test_the_threshold_itself_is_blocked(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=0.5))
        checker = ParameterWideningChecker(classifier=classifier)
        assert await checker.check((_WIDENABLE,)) != ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=0.7))
        checker = ParameterWideningChecker(classifier=classifier, threshold=0.8)
        assert await checker.check((_WIDENABLE,)) == ""

    async def test_files_without_candidates_never_reach_the_classifier(self) -> None:
        classifier = FakeClassifier(ParameterWideningVerdicts(widenable=1.0))
        checker = ParameterWideningChecker(classifier=classifier)
        assert await checker.check((_PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="no key"))
        message = await ParameterWideningChecker(classifier=classifier).check(
            (_WIDENABLE,)
        )
        assert "(no key)" in message
        assert "parameter widening check" in message
        assert "fails closed" in message

    async def test_each_method_is_one_request_to_the_service(self) -> None:
        response = SystemOneResponse(
            model="jev",
            usage=Usage(),
            answers={"widenable": NoulAnswer(type="noul", noul=0.0)},
        )
        with patch.object(
            AsyncTypeSafeClient,
            AsyncTypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ) as asked:
            await ParameterWideningChecker().check((_TWO_METHODS,))
        assert asked.call_count == 2

    def test_the_default_classifier_is_jev_with_its_own_cache(self) -> None:
        classifier = ParameterWideningChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, SqliteCache)
        assert classifier.cache.namespace == "ParameterWideningVerdicts"
