from agentic_hooks.classifier import ClassificationFailure
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.postgres import PostgresCache
from agentic_hooks.hooks.dto_method_check import FILE_INSTRUCTION
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts
from tests.dto_sources import PLAIN, VALIDATED
from tests.fakes import FakeClassifier


class TestValidatorChecker:
    async def test_a_validator_that_hints_could_replace_is_blocked(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.9))
        message = await ValidatorChecker(classifier=classifier).check((VALIDATED,))
        assert message == (
            "Blocked: Jev classified these @model_validator methods as "
            "expressible with type hints:\n  v.py:5 V.check\n"
        )

    async def test_the_classifier_is_asked_about_the_whole_file(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.0))
        await ValidatorChecker(classifier=classifier).check((VALIDATED,))
        assert classifier.instructions == [FILE_INSTRUCTION]
        assert classifier.seen == [VALIDATED]

    async def test_a_validator_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.1))
        assert await ValidatorChecker(classifier=classifier).check((VALIDATED,)) == ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.6))
        checker = ValidatorChecker(classifier=classifier, threshold=0.7)
        assert await checker.check((VALIDATED,)) == ""

    async def test_files_without_validators_never_reach_the_classifier(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=1.0))
        assert await ValidatorChecker(classifier=classifier).check((PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="no key"))
        message = await ValidatorChecker(classifier=classifier).check((VALIDATED,))
        assert "(no key)" in message
        assert "validator check" in message
        assert "fails closed" in message

    def test_the_default_classifier_is_jev_with_a_cache(self) -> None:
        classifier = ValidatorChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, PostgresCache)
        assert classifier.cache.namespace == "FileCriteria"
