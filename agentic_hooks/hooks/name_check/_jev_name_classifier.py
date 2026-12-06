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
from agentic_hooks.hooks.name_check._name_form import Form, NameForm

_INSTRUCTION = "Is the Python identifier in `{key}` noun-based or verb-based?"
_CRITERIA = {
    Form.noun.value: (
        "It names a thing or a value, such as level, resource_amount, "
        "BuildingQueue or CostGetter."
    ),
    Form.verb.value: (
        "It names an action or a question to answer, such as get_level, "
        "build, ScheduleBuilding, is_ready or can_be_performed."
    ),
}


class JevNameClassifier(BaseModel):
    """Asks Jev whether each name is noun-based or verb-based.

    Uncached names share a request, ``batch_size`` at a time, and each answer
    is cached under the name alone.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    cache: InstanceOf[Cache[NameForm]]
    model: str = "jev-1.13.0"
    batch_size: PositiveInt = 50

    async def classify(
        self, names: tuple[str, ...]
    ) -> tuple[Form, ...] | ClassificationFailure:
        """One form per name, in order, or the first failure."""
        forms: dict[str, Form] = {}
        for name in dict.fromkeys(names):
            cached = await asyncio.to_thread(self.cache.get, self._file(name))
            if isinstance(cached, CacheFailure):
                return ClassificationFailure(reason=f"cache: {cached.reason}")
            if cached is not None:
                forms[name] = cached.form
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
                forms[name] = answer.form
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
                    NameForm.model_validate({"form": answer.choice})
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
