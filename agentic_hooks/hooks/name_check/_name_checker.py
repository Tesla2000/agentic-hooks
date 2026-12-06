from collections.abc import Mapping

from pydantic import Field, InstanceOf

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.model_provider import Probability
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check._jev_name_classifier import (
    JevNameClassifier,
)
from agentic_hooks.hooks.name_check._name_finder import NameFinder
from agentic_hooks.hooks.name_check._name_form import (
    NameForm,
    NameFormProvider,
)
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._word_dictionary import WordDictionary


class NameChecker(FileChecker):
    """Blocks method names that are not verbs and other names that are not nouns.

    Single words are looked up in a dictionary. For the rest, a name passes
    when the probability of the form it must have reaches
    ``threshold``, so a word that reads both ways passes either way.
    """

    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    model: str = "jev-1.13.0"
    classifier: InstanceOf[JevNameClassifier] = Field(
        default_factory=lambda data: JevNameClassifier(
            model=data["model"],
            cache=CacheFactory[NameForm]().create_cache(
                {
                    **data["cache_config"],
                    "model_provider": NameFormProvider(),
                    "namespace": NameForm.__name__,
                }
            ),
        )
    )
    threshold: Probability = 0.35
    name_finder: NameFinder = Field(default_factory=NameFinder)
    dictionary: WordDictionary = Field(default_factory=WordDictionary)

    async def check(self, files: tuple[SourceFile, ...]) -> str:
        reports = tuple(
            report for file in files for report in self.name_finder.reports(file)
        )
        looked_up = tuple(
            self.dictionary.accepts(r.name, verb=r.kind is NameKind.method)
            for r in reports
        )
        unknown = tuple(
            report
            for report, known in zip(reports, looked_up, strict=True)
            if known is None
        )
        forms = (
            await self.classifier.classify(
                tuple(SourceFile(label=r.label, source=r.name) for r in unknown)
            )
            if unknown
            else ()
        )
        if isinstance(forms, ClassificationFailure):
            return (
                "Blocked: could not get usable answers from Jev on the name "
                f"check ({forms.reason}). This check fails closed.\n"
            )
        scores = iter(
            (verb if report.kind is NameKind.method else 1 - verb) >= self.threshold
            for report, verb in zip(unknown, forms, strict=True)
        )
        lines = "".join(
            f"  {report.label}:{report.line} {report.qualified_name}: "
            f"{report.kind} names must be "
            f"{'verb' if report.kind is NameKind.method else 'noun'}-based\n"
            for report, known in zip(reports, looked_up, strict=True)
            if not (next(scores) if known is None else known)
        )
        return f"Blocked: these names break the naming rule:\n{lines}" if lines else ""
