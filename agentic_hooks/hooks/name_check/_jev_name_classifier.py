import asyncio
from itertools import batched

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

_INSTRUCTION = "Could `{key}` be read as a command telling someone to do something?"
_CRITERIA = {"verb": "Yes.", "noun": "No."}


class JevNameClassifier(BaseModel):
    """Asks Jev how likely each name is to read as a verb.

    Uncached names share a request, ``batch_size`` at a time, and each answer
    is cached under the name alone.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    cache: InstanceOf[Cache[NameForm]]
    model: str = "jev-1.13.0"
    batch_size: PositiveInt = 50

    async def classify(
        self, names: tuple[str, ...]
    ) -> tuple[float, ...] | ClassificationFailure:
        """One verb probability per name, in order, or the first failure."""
        forms: dict[str, float] = {}
        for name in dict.fromkeys(names):
            cached = await asyncio.to_thread(self.cache.get, self._file(name))
            if isinstance(cached, CacheFailure):
                return ClassificationFailure(reason=f"cache: {cached.reason}")
            if cached is not None:
                forms[name] = cached.verb
        uncached = tuple(name for name in dict.fromkeys(names) if name not in forms)
        for batch in batched(uncached, self.batch_size):
            answers = await self._ask(batch)
            if isinstance(answers, ClassificationFailure):
                return answers
            for name, answer in zip(batch, answers, strict=True):
                stored = await asyncio.to_thread(
                    self.cache.put, self._file(name), answer
                )
                if isinstance(stored, CacheFailure):
                    return ClassificationFailure(reason=f"cache: {stored.reason}")
                forms[name] = answer.verb
        return tuple(forms[name] for name in names)

    async def _ask(
        self, names: tuple[str, ...]
    ) -> tuple[NameForm, ...] | ClassificationFailure:
        keys = tuple(f"name_{index}" for index in range(len(names)))
        try:
            async with AsyncTypeSafeClient(model=self.model) as client:
                response = await client.system_one(
                    state=dict(zip(keys, names, strict=True)),
                    questions={
                        key: Choice(
                            instructions=_INSTRUCTION.format(key=key),
                            criteria=_CRITERIA,
                        )
                        for key in keys
                    },
                )
            answers = tuple(response.answers.get(key) for key in keys)
            return (
                tuple(
                    NameForm.model_validate({"verb": answer.probabilities.get("verb")})
                    for answer in answers
                    if isinstance(answer, ChoiceAnswer)
                )
                if all(isinstance(a, ChoiceAnswer) for a in answers)
                else (ClassificationFailure(reason="Jev left a name unanswered"))
            )
        except (TypeSafeError, ValidationError) as exc:
            return ClassificationFailure(reason=str(exc))

    @staticmethod
    def _file(name: str) -> SourceFile:
        return SourceFile(label=name, source=name)
