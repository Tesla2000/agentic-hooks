from collections.abc import Mapping

from pydantic import ConfigDict, Field, InstanceOf

from agentic_hooks.classifier import ClassificationFailure, Classifies, SourceFile
from agentic_hooks.classifier.cache import Cache
from agentic_hooks.classifier.cache._default_cache_type import DefaultCacheType
from agentic_hooks.classifier.cache.factory import CacheFactory
from agentic_hooks.classifier.factory import ClassifierFactory
from agentic_hooks.classifier.model_provider import ModelProvider, Probability
from agentic_hooks.hooks.dto_method_check import FileChecker
from agentic_hooks.hooks.name_check._name_finder import NameFinder
from agentic_hooks.hooks.name_check._name_form import (
    NameForm,
    NameFormProvider,
)
from agentic_hooks.hooks.name_check._name_kind import NameKind
from agentic_hooks.hooks.name_check._word_dictionary import WordDictionary

NAME_INSTRUCTION = (
    "The text below is a single identifier from Python code. "
    "Could it be read as a command telling someone to do something?"
)


class NameChecker(FileChecker):
    """Blocks method names that are not verbs and other names that are not nouns.

    Single words are looked up in a dictionary. For the rest, a name passes
    when the probability of the form it must have reaches
    ``threshold``, so a word that reads both ways passes either way.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    cache_config: Mapping[str, object] = Field(
        default_factory=lambda: {"type": DefaultCacheType().cache_type.value}
    )
    classifier_config: Mapping[str, object] = {"type": "jev"}
    model_provider: InstanceOf[ModelProvider[NameForm]] = Field(
        default_factory=NameFormProvider
    )
    cache_factory: InstanceOf[CacheFactory[NameForm]] = Field(
        default_factory=CacheFactory[NameForm]
    )
    classifier_factory: InstanceOf[ClassifierFactory[NameForm]] = Field(
        default_factory=ClassifierFactory[NameForm]
    )
    cache: InstanceOf[Cache[NameForm]] = Field(
        default_factory=lambda data: data["cache_factory"].create_cache(
            {
                **data["cache_config"],
                "model_provider": data["model_provider"],
                "namespace": NameForm.__name__,
            }
        )
    )
    classifier: Classifies[NameForm] = Field(
        default_factory=lambda data: data["classifier_factory"].create_classifier(
            {
                **data["classifier_config"],
                "model_provider": data["model_provider"],
                "cache": data["cache"],
            }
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
        asked = {r.name: SourceFile(label=r.label, source=r.name) for r in unknown}
        forms = (
            await self.classifier.classify_all(tuple(asked.values()), NAME_INSTRUCTION)
            if asked
            else ()
        )
        if isinstance(forms, ClassificationFailure):
            return (
                "Blocked: could not get usable answers from the classifier on the name "
                f"check ({forms.reason}). This check fails closed.\n"
            )
        verbs = {name: form.verb for name, form in zip(asked, forms, strict=True)}
        scores = iter(
            (
                verbs[report.name]
                if report.kind is NameKind.method
                else 1 - verbs[report.name]
            )
            >= self.threshold
            for report in unknown
        )
        lines = "".join(
            f"  {report.label}:{report.line} {report.qualified_name}: "
            f"{report.kind} names must be "
            f"{'verb' if report.kind is NameKind.method else 'noun'}-based\n"
            for report, known in zip(reports, looked_up, strict=True)
            if not (next(scores) if known is None else known)
        )
        return f"Blocked: these names break the naming rule:\n{lines}" if lines else ""
