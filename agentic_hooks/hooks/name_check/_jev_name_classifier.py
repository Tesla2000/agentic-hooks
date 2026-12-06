import asyncio
from collections.abc import Mapping

from pydantic import (
    BaseModel,
    ConfigDict,
    InstanceOf,
    PositiveInt,
    ValidationError,
)
from typesafe_sdk import AsyncTypeSafeClient, Choice, ChoiceAnswer, TypeSafeError

from agentic_hooks.classifier import ClassificationFailure, SourceFile
from agentic_hooks.classifier.cache import Cache, CacheFailure
from agentic_hooks.hooks.name_check._name_form import NameForm

_INSTRUCTION = "Could `name` be read as a command telling someone to do something?"
_CRITERIA = {"verb": "Yes.", "noun": "No."}


class JevNameClassifier(BaseModel):
    """Asks Jev how likely each name is to read as a verb.

    Each uncached name gets a request of its own, because other names in a
    request shift the score. The answer is cached under the name alone.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    cache: InstanceOf[Cache[NameForm]]
    model: str = "jev-1.13.0"
    max_concurrency: PositiveInt = 16

    async def classify(
        self, names: tuple[str, ...]
    ) -> tuple[float, ...] | ClassificationFailure:
        """One verb probability per name, in order, or the first failure."""
        unique = tuple(dict.fromkeys(names))
        cached = await asyncio.to_thread(
            self.cache.get_many, tuple(map(self._file, unique))
        )
        if isinstance(cached, CacheFailure):
            return ClassificationFailure(reason=f"cache: {cached.reason}")
        forms = {
            name: form
            for name, form in zip(unique, cached, strict=True)
            if form is not None
        }
        uncached = tuple(name for name in unique if name not in forms)
        if uncached:
            answers = await self._ask_all(uncached)
            if isinstance(answers, ClassificationFailure):
                return answers
            forms.update(answers)
        return tuple(forms[name].verb for name in names)

    async def _ask_all(
        self, names: tuple[str, ...]
    ) -> Mapping[str, NameForm] | ClassificationFailure:
        """Asks in parallel and caches every answer, even if another fails."""
        slots = asyncio.Semaphore(self.max_concurrency)
        try:
            async with AsyncTypeSafeClient(model=self.model) as client:
                results = await asyncio.gather(
                    *(self._ask(client, slots, name) for name in names)
                )
        except TypeSafeError as exc:
            return ClassificationFailure(reason=str(exc))
        answered = {
            name: result
            for name, result in zip(names, results, strict=True)
            if isinstance(result, NameForm)
        }
        stored = await asyncio.to_thread(
            self.cache.put_many,
            tuple(map(self._file, answered)),
            tuple(answered.values()),
        )
        if isinstance(stored, CacheFailure):
            return ClassificationFailure(reason=f"cache: {stored.reason}")
        return next(
            (r for r in results if isinstance(r, ClassificationFailure)),
            answered,
        )

    async def _ask(
        self,
        client: AsyncTypeSafeClient,
        slots: asyncio.Semaphore,
        name: str,
    ) -> NameForm | ClassificationFailure:
        try:
            async with slots:
                response = await client.system_one(
                    state={"name": name},
                    questions={
                        "name": Choice(instructions=_INSTRUCTION, criteria=_CRITERIA)
                    },
                )
            answer = response.answers.get("name")
            if not isinstance(answer, ChoiceAnswer):
                return ClassificationFailure(reason="Jev left a name unanswered")
            return NameForm.model_validate({"verb": answer.probabilities.get("verb")})
        except (TypeSafeError, ValidationError) as exc:
            return ClassificationFailure(reason=str(exc))

    @staticmethod
    def _file(name: str) -> SourceFile:
        return SourceFile(label=name, source=name)
