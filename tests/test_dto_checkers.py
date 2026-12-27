from unittest.mock import patch

from typesafe_sdk import AsyncTypeSafeClient, NoulAnswer, SystemOneResponse, Usage

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.sqlite import SqliteCache
from agentic_hooks.hooks.dto_method_check import (
    FILE_INSTRUCTION,
    CheckSuite,
    FileChecker,
    FileCriteria,
)
from agentic_hooks.hooks.dto_method_check._class_criteria import ClassCriteria
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._file_verdicts import FileVerdicts
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.dto_method_check._validator_criteria import ValidatorCriteria
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts
from agentic_hooks.hooks.stop_typeguard_actions._branded_review_checker import (
    BrandedReviewChecker,
)
from tests.fakes import FakeClassifier

_DTO = SourceFile(
    "m.py",
    "class Resources:\n    wood: int\n\n    def total(self) -> int:\n        return self.wood\n",
)
_PLAIN = SourceFile("p.py", "class Plain:\n    wood: int\n")
_VALIDATED = SourceFile(
    "v.py",
    "class V(BaseModel):\n    x: int\n\n"
    "    @model_validator(mode='after')\n"
    "    def check(self) -> 'V':\n        return self\n",
)


class TestClassCriteria:
    def test_the_model_is_the_class_verdicts(self) -> None:
        assert ClassCriteria().get_model() is ClassVerdicts

    def test_its_only_verdict_is_a_probability_with_a_description(self) -> None:
        field = ClassVerdicts.model_fields["data"]
        assert list(ClassVerdicts.model_fields) == ["data"]
        assert field.description
        assert ClassVerdicts(data=1.0).data == 1.0


class TestDtoMethodChecker:
    async def test_a_likely_data_class_with_methods_is_blocked(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.9))
        message = await DtoMethodChecker(classifier=classifier).check((_DTO,))
        assert message.startswith(
            "Blocked: Jev classified these classes as data classes (DTOs)"
        )
        assert "  m.py:1 Resources: total\n" in message
        assert "Allowed on a data class: dunders" in message

    async def test_the_classifier_is_asked_about_the_whole_file(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.0))
        await DtoMethodChecker(classifier=classifier).check((_DTO,))
        assert classifier.instructions == [FILE_INSTRUCTION]
        assert classifier.seen == [_DTO]

    async def test_a_class_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.49))
        assert await DtoMethodChecker(classifier=classifier).check((_DTO,)) == ""

    async def test_the_threshold_itself_is_flagged(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.5))
        assert await DtoMethodChecker(classifier=classifier).check((_DTO,)) != ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.7))
        checker = DtoMethodChecker(classifier=classifier, threshold=0.8)
        assert await checker.check((_DTO,)) == ""

    async def test_files_without_candidate_classes_never_reach_the_classifier(
        self,
    ) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=1.0))
        assert await DtoMethodChecker(classifier=classifier).check((_PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="Jev is down"))
        message = await DtoMethodChecker(classifier=classifier).check((_DTO,))
        assert "(Jev is down)" in message
        assert "DTO check" in message
        assert "fails closed" in message

    async def test_only_the_offending_classes_are_listed(self) -> None:
        other = SourceFile(
            "o.py", "class Service:\n    def run(self) -> None:\n        pass\n"
        )
        classifier = FakeClassifier(
            lambda file: ClassVerdicts(data=1.0 if "Resources" in file.source else 0.0)
        )
        message = await DtoMethodChecker(classifier=classifier).check((_DTO, other))
        assert "Resources" in message
        assert "Service" not in message

    def test_the_default_classifier_is_jev_with_a_cache(self) -> None:
        classifier = DtoMethodChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, SqliteCache)
        assert classifier.cache.namespace == "FileCriteria"


class TestValidatorCriteria:
    def test_the_model_is_the_validator_verdicts(self) -> None:
        assert ValidatorCriteria().get_model() is ValidatorVerdicts
        assert list(ValidatorVerdicts.model_fields) == ["hints"]
        assert ValidatorVerdicts.model_fields["hints"].description


class TestValidatorChecker:
    async def test_a_validator_that_hints_could_replace_is_blocked(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.9))
        message = await ValidatorChecker(classifier=classifier).check((_VALIDATED,))
        assert message == (
            "Blocked: Jev classified these @model_validator methods as "
            "expressible with type hints:\n  v.py:5 V.check\n"
        )

    async def test_the_classifier_is_asked_about_the_whole_file(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.0))
        await ValidatorChecker(classifier=classifier).check((_VALIDATED,))
        assert classifier.instructions == [FILE_INSTRUCTION]
        assert classifier.seen == [_VALIDATED]

    async def test_a_validator_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.1))
        assert await ValidatorChecker(classifier=classifier).check((_VALIDATED,)) == ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=0.6))
        checker = ValidatorChecker(classifier=classifier, threshold=0.7)
        assert await checker.check((_VALIDATED,)) == ""

    async def test_files_without_validators_never_reach_the_classifier(self) -> None:
        classifier = FakeClassifier(ValidatorVerdicts(hints=1.0))
        assert await ValidatorChecker(classifier=classifier).check((_PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="no key"))
        message = await ValidatorChecker(classifier=classifier).check((_VALIDATED,))
        assert "(no key)" in message
        assert "validator check" in message
        assert "fails closed" in message

    def test_the_default_classifier_is_jev_with_a_cache(self) -> None:
        classifier = ValidatorChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, SqliteCache)
        assert classifier.cache.namespace == "FileCriteria"


class TestFileCriteria:
    def test_the_model_holds_every_verdict_about_a_file(self) -> None:
        assert FileCriteria().get_model() is FileVerdicts
        assert set(FileVerdicts.model_fields) == {
            "data",
            "hints",
            "redundant_check",
            "incomplete_check",
            "unbranded",
        }

    async def test_every_check_of_a_file_shares_one_request(self) -> None:
        file = SourceFile(
            "a.py",
            _DTO.source + _VALIDATED.source + "class _Wait:\n"
            "    def can_be_performed(self, a: A) -> TypeGuard[B]:\n"
            "        return True\n"
            "    def perform(self, a: B) -> A:\n        return a\n",
        )
        response = SystemOneResponse(
            model="jev",
            usage=Usage(),
            answers={
                name: NoulAnswer(type="noul", noul=0.0)
                for name in FileVerdicts.model_fields
            },
        )
        with patch.object(
            AsyncTypeSafeClient,
            AsyncTypeSafeClient.system_one.__name__,
            autospec=True,
            return_value=response,
        ) as asked:
            await CheckSuite(checkers=(DtoMethodChecker(), ValidatorChecker())).check(
                (file,)
            )
            await BrandedReviewChecker().check((file,))
        assert asked.call_count == 1


class _Says(FileChecker):
    text: str

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        return f"{self.text}:{len(files)}\n"


class TestCheckSuite:
    async def test_joins_what_every_checker_reports_in_order(self) -> None:
        suite = CheckSuite(checkers=(_Says(text="a"), _Says(text="b")))
        assert await suite.check((_DTO, _PLAIN)) == "a:2\nb:2\n"

    async def test_no_checkers_report_nothing(self) -> None:
        assert await CheckSuite(checkers=()).check((_DTO,)) == ""

    def test_by_default_it_runs_every_classifier_check(self) -> None:
        kinds = [type(checker) for checker in CheckSuite().checkers]
        assert kinds == [
            DtoMethodChecker,
            ValidatorChecker,
            ReturnNarrowingChecker,
            ParameterWideningChecker,
        ]

    async def test_a_suite_of_real_checkers_reports_both_kinds(self) -> None:
        suite = CheckSuite(
            checkers=(
                DtoMethodChecker(classifier=FakeClassifier(ClassVerdicts(data=1.0))),
                ValidatorChecker(
                    classifier=FakeClassifier(ValidatorVerdicts(hints=1.0))
                ),
            )
        )
        message = await suite.check((_DTO, _VALIDATED))
        assert "data classes (DTOs)" in message
        assert "@model_validator" in message
