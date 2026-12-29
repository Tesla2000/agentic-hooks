from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier._jev import JevClassifier
from agentic_hooks.classifier.cache.postgres import PostgresCache
from agentic_hooks.hooks.dto_method_check import FILE_INSTRUCTION
from agentic_hooks.hooks.dto_method_check._class_verdicts import ClassVerdicts
from agentic_hooks.hooks.dto_method_check._dto_method_checker import DtoMethodChecker
from tests.dto_sources import DTO, PLAIN
from tests.fakes import FakeClassifier


class TestDtoMethodChecker:
    async def test_a_likely_data_class_with_methods_is_blocked(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.9))
        message = await DtoMethodChecker(classifier=classifier).check((DTO,))
        assert message.startswith(
            "Blocked: Jev classified these classes as data classes (DTOs)"
        )
        assert "  m.py:1 Resources: total\n" in message
        assert "Allowed on a data class: dunders" in message

    async def test_the_classifier_is_asked_about_the_whole_file(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.0))
        await DtoMethodChecker(classifier=classifier).check((DTO,))
        assert classifier.instructions == [FILE_INSTRUCTION]
        assert classifier.seen == [DTO]

    async def test_a_class_below_the_threshold_passes(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.49))
        assert await DtoMethodChecker(classifier=classifier).check((DTO,)) == ""

    async def test_the_threshold_itself_is_flagged(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.5))
        assert await DtoMethodChecker(classifier=classifier).check((DTO,)) != ""

    async def test_the_threshold_is_configurable(self) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=0.7))
        checker = DtoMethodChecker(classifier=classifier, threshold=0.8)
        assert await checker.check((DTO,)) == ""

    async def test_files_without_candidate_classes_never_reach_the_classifier(
        self,
    ) -> None:
        classifier = FakeClassifier(ClassVerdicts(data=1.0))
        assert await DtoMethodChecker(classifier=classifier).check((PLAIN,)) == ""
        assert classifier.seen == []

    async def test_a_classifier_failure_fails_closed(self) -> None:
        classifier = FakeClassifier(ClassificationFailure(reason="Jev is down"))
        message = await DtoMethodChecker(classifier=classifier).check((DTO,))
        assert "(Jev is down)" in message
        assert "DTO check" in message
        assert "fails closed" in message

    async def test_only_the_offending_classes_are_listed(self) -> None:
        other = SourceFile(
            "o.py", "class Service:\n    def run(self) -> None:\n        pass\n"
        )
        classifier = FakeClassifier(
            lambda file: ClassVerdicts(data=float("Resources" in file.source))
        )
        message = await DtoMethodChecker(classifier=classifier).check((DTO, other))
        assert "Resources" in message
        assert "Service" not in message

    def test_the_default_classifier_is_jev_with_a_cache(self) -> None:
        classifier = DtoMethodChecker().classifier
        assert isinstance(classifier, JevClassifier)
        assert isinstance(classifier.cache, PostgresCache)
        assert classifier.cache.namespace == "FileCriteria"
