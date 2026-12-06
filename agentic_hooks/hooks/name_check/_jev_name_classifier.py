import asyncio

from pydantic import (
    BaseModel,
    ConfigDict,
    InstanceOf,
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
        for name in dict.fromkeys(names):
            if name in forms:
                continue
            answer = await self._ask(name)
            if isinstance(answer, ClassificationFailure):
                return answer
            stored = await asyncio.to_thread(self.cache.put, self._file(name), answer)
            if isinstance(stored, CacheFailure):
                return ClassificationFailure(reason=f"cache: {stored.reason}")
            forms[name] = answer.verb
        return tuple(forms[name] for name in names)

    async def _ask(self, name: str) -> NameForm | ClassificationFailure:
        try:
            async with AsyncTypeSafeClient(model=self.model) as client:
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
