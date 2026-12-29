from collections.abc import Iterable

from agentic_hooks.classifier import SourceFile
from agentic_hooks.hooks.dto_method_check import CheckSuite, FileChecker
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from agentic_hooks.hooks.dto_method_check._parameter_widening_checker import (
    ParameterWideningChecker,
)
from agentic_hooks.hooks.dto_method_check._return_narrowing_checker import (
    ReturnNarrowingChecker,
)
from agentic_hooks.hooks.dto_method_check._validator_checker import ValidatorChecker
from agentic_hooks.hooks.dto_method_check._validator_verdicts import ValidatorVerdicts
from tests.dto_sources import DTO, PLAIN, VALIDATED
from tests.fakes import FakeClassifier


class _Says(FileChecker):
    text: str

    async def check(self, files: Iterable[SourceFile]) -> str:
        return f"{self.text}:{len(tuple(files))}\n"


class TestCheckSuite:
    async def test_joins_what_every_checker_reports_in_order(self) -> None:
        suite = CheckSuite(checkers=(_Says(text="a"), _Says(text="b")))
        assert await suite.check((DTO, PLAIN)) == "a:2\nb:2\n"

    async def test_no_checkers_report_nothing(self) -> None:
        assert await CheckSuite(checkers=()).check((DTO,)) == ""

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
        message = await suite.check((DTO, VALIDATED))
        assert "data classes (DTOs)" in message
        assert "@model_validator" in message
