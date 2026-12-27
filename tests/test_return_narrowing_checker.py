from unittest.mock import patch

from typesafe_sdk import AsyncTypeSafeClient, NoulAnswer, SystemOneResponse, Usage

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    RETURN_NARROWING_INSTRUCTION,
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_criteria import (
    ReturnNarrowingCriteria,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_verdicts import (
    ReturnNarrowingVerdicts,
)
from tests.fakes import FakeClassifier

_NARROWABLE = SourceFile(
    "m.py", "class C:\n    def is_capital(self) -> bool:\n        return True\n"
)
_METHOD = SourceFile("m.py", "def is_capital(self) -> bool:\n    return True")
_TWO_METHODS = SourceFile(
    "m.py",
    "class C:\n"
    "    def a(self) -> Sequence[int]:\n        return [1]\n"
    "    def b(self) -> int:\n        return 1\n",
)
_PLAIN = SourceFile("p.py", "class Plain:\n    wood: int\n")


class TestReturnNarrowingCriteria:
    def test_the_model_is_the_return_narrowing_verdicts(self) -> None:
        assert ReturnNarrowingCriteria().get_model() is ReturnNarrowingVerdicts
        assert list(ReturnNarrowingVerdicts.model_fields) == ["narrowable"]
        assert ReturnNarrowingVerdicts.model_fields["narrowable"].description


class TestReturnNarrowingChecker:
    async def test_a_narrowable_return_is_blocked_with_its_annotation(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=0.9))
        message = await ReturnNarrowingChecker(classifier=classifier).check(
            (_NARROWABLE,)
        )
        assert message == (
            "Blocked: Jev classified these methods as returning a wider type than "
            "they return. Annotate them with the concrete type they return (for "
            "example list instead of Sequence):\n"
            "  m.py:2 C.is_capital -> bool\n"
        )

    async def test_each_method_gets_its_own_verdict(self) -> None:
        classifier = FakeClassifier(
            lambda file: ReturnNarrowingVerdicts(
                narrowable=1.0 if "Sequence" in file.source else 0.0
            )
        )
        message = await ReturnNarrowingChecker(classifier=classifier).check(
            (_TWO_METHODS,)
        )
        assert "C.a -> Sequence[int]" in message
        assert "C.b" not in message

    async def test_each_method_is_asked_with_its_own_source(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=0.0))
        await ReturnNarrowingChecker(classifier=classifier).check((_NARROWABLE,))
        assert classifier.instructions == [RETURN_NARROWING_INSTRUCTION]
        assert classifier.seen == [_METHOD]

    async def test_a_return_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=0.49))
        checker = ReturnNarrowingChecker(classifier=classifier)
        assert await checker.check((_NARROWABLE,)) == ""

    async def test_the_threshold_itself_is_blocked(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=0.5))
        checker = ReturnNarrowingChecker(classifier=classifier)
        assert await checker.check((_NARROWABLE,)) != ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=0.7))
        checker = ReturnNarrowingChecker(classifier=classifier, threshold=0.8)
        assert await checker.check((_NARROWABLE,)) == ""

    async def test_files_without_candidates_never_reach_the_classifier(self) -> None:
        classifier = FakeClassifier(ReturnNarrowingVerdicts(narrowable=1.0))
        checker = ReturnNarrowingChecker(classifier=classifier)
        assert await checker.check((_PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="no key"))
        message = await ReturnNarrowingChecker(classifier=classifier).check(
            (_NARROWABLE,)
        )
        assert "(no key)" in message
        assert "return narrowing check" in message
        assert "fails closed" in message

    async def test_each_method_is_one_request_to_the_service(self) -> None:
        response = SystemOneResponse(
            model="jev",
            usage=Usage(),
            answers={"narrowable": NoulAnswer(type="noul", noul=0.0)},
        )
        with patch.object(
            AsyncTypeSafeClient,
            AsyncTypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ) as asked:
            await ReturnNarrowingChecker().check((_TWO_METHODS,))
        assert asked.call_count == 2

    def test_the_default_classifier_is_jev_with_its_own_cache(self) -> None:
        classifier = ReturnNarrowingChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, SqliteCache)
        assert classifier.cache.namespace == "ReturnNarrowingVerdicts"
